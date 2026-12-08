from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.enums import RolNombre, TipoEvaluacionCodigo
from app.models.evaluacion import Evaluacion
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import dashboard_repository as repo
from app.schemas._common import ahora_peru
from app.schemas.dashboard import (DashboardFiltros, DashboardIMC, DashboardSaltoVertical,
    SeguimientoIndividual, CumplimientoNotificaciones)
from app.schemas.dashboard_api import DashboardGeneralAPI
from app.utils.autorizacion import autorizar_actor
from app.utils.estadisticas import resumir_valores, calcular_variacion, normalizar_json

IMC = TipoEvaluacionCodigo.IMC
SALTO = TipoEvaluacionCodigo.SALTO_VERTICAL
MAX_MUESTRA = 50_000
MAX_PERIODOS = 367


def _error(mensaje):
    return AppError(422, mensaje, 'ERROR_VALIDACION')


def _alcance(filtros, corte, *, tipo=None, historial=False):
    datos = filtros.model_dump()
    if tipo is not None:
        if filtros.tipo_evaluacion not in (None, tipo):
            raise _error('El tipo solicitado es incompatible con los filtros')
        datos['tipo_evaluacion'] = tipo
    if historial and filtros.modo != 'HISTORIAL':
        raise _error('Esta operación exige el modo HISTORIAL')
    limite = corte + timedelta(seconds=1)
    hasta = filtros.hasta or limite
    if hasta > limite:
        raise _error('El límite del período no puede superar la hora actual')
    datos['hasta'] = hasta
    if filtros.modo != 'ULTIMA_HASTA_CORTE':
        desde = filtros.desde or max(datetime(1000, 1, 1), hasta - timedelta(days=90))
        if desde > hasta or hasta - desde > timedelta(days=366):
            raise _error('El período debe ser válido y no superar 366 días')
        datos['desde'] = desde
    return DashboardFiltros.model_validate(datos)


def _corte():
    return ahora_peru().replace(tzinfo=None, microsecond=0)


def _inicio(fecha, periodo):
    fecha = fecha.replace(hour=0, minute=0, second=0, microsecond=0)
    if periodo == 'dia':
        return fecha
    if periodo == 'mes':
        return fecha.replace(day=1)
    raise _error('Período permitido: dia o mes')


def _siguiente(inicio, periodo):
    if periodo == 'dia':
        return inicio + timedelta(days=1)
    return (inicio.replace(day=28) + timedelta(days=4)).replace(day=1)


def _intervalos(filtros, periodo, filas):
    por_fecha = {fila['periodo']: fila for fila in filas}
    if filtros.desde is None:
        # No rellenar años históricos que no tienen datos ni límite inferior.
        inicios = sorted(por_fecha)
    else:
        inicios = []
        if filtros.desde < filtros.hasta:
            inicio = _inicio(filtros.desde, periodo)
            while inicio < filtros.hasta:
                inicios.append(inicio)
                inicio = _siguiente(inicio, periodo)
    if len(inicios) > MAX_PERIODOS:
        raise _error('Demasiados períodos; reduzca el alcance o agrupe por mes')
    for inicio in inicios:
        desde = max(inicio, filtros.desde or inicio)
        hasta = min(_siguiente(inicio, periodo), filtros.hasta)
        if desde < hasta:
            fila = por_fecha.get(inicio, {})
            yield inicio, dict(desde=desde, hasta=hasta, evaluaciones=int(fila.get('evaluaciones', 0)),
                               trabajadores_unicos=int(fila.get('trabajadores_unicos', 0)))


def _elegibles(corte):
    # REGISTRAR_EVALUACION se genera en la transacción del registro validado.
    # No inferir la elegibilidad de flags actuales ni de la mera existencia de un envío.
    return select(Evaluacion.id_evaluacion).join(Auditoria,
        Auditoria.id_entidad == Evaluacion.id_evaluacion).where(
        Auditoria.accion == 'REGISTRAR_EVALUACION', Auditoria.entidad == 'evaluacion',
        Auditoria.id_usuario == Evaluacion.id_usuario_registro,
        Auditoria.fecha >= Evaluacion.fecha_registro, Auditoria.fecha <= corte)


def _cumplimiento(conteos):
    maduras = conteos['notificadas_en_plazo'] - conteos['notificadas_en_plazo_abierto']
    porcentaje = normalizar_json(maduras / conteos['plazo_vencido'] * 100) if conteos['plazo_vencido'] else None
    return CumplimientoNotificaciones(**conteos, porcentaje_cumplimiento=porcentaje)


def general(db: Session, filtros: DashboardFiltros, *, actor: Usuario, periodo='mes') -> DashboardGeneralAPI:
    corte = _corte()
    try:
        actual = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.MEDICO_OCUPACIONAL)
        if actual.rol.nombre == RolNombre.ADMINISTRADOR and (filtros.id_trabajador is not None or filtros.sexo is not None):
            raise AppError(403, 'El dashboard administrativo no admite filtros individuales ni por sexo', 'ACCESO_DENEGADO')
        f = _alcance(filtros, corte, historial=True)
        _inicio(corte, periodo)
        a = repo.resumen_administrativo(db, id_empresa=f.id_empresa)
        conteos = repo.resumen_evaluaciones(db, f)
        tipos = repo.evaluaciones_por_tipo(db, f)
        periodos = repo.evaluaciones_por_periodo(db, f, periodo=periodo)
        notificaciones = repo.cumplimiento_notificaciones(db, f, fecha_corte=corte, elegibles=_elegibles(corte))
    finally:
        db.rollback()
    actuales = dict(id_empresa=f.id_empresa,
        empresas=dict(activos=a['empresas_activas'], inactivos=a['empresas_inactivas']),
        trabajadores=dict(activos=a['trabajadores_activos'], inactivos=a['trabajadores_inactivos']),
        correos=dict(verificados=a['correos_verificados'], no_verificados=a['correos_no_verificados']))
    resultado = _cumplimiento(notificaciones)
    sin_evidencia = resultado.evaluaciones_registradas - resultado.evaluaciones_elegibles
    return DashboardGeneralAPI(**conteos, fecha_corte=corte, actuales=actuales, filtros_historicos=f,
        por_tipo=tipos, por_periodo=[fila for _, fila in _intervalos(f, periodo, periodos)],
        notificaciones=resultado if sin_evidencia == 0 else None,
        notificaciones_cohorte_demostrada=resultado if sin_evidencia else None,
        evaluaciones_sin_evidencia=sin_evidencia)


def _verificar_muestra(cantidad):
    if cantidad > MAX_MUESTRA:
        raise _error('La muestra supera 50000 evaluaciones; reduzca el alcance')


def _grupos(valores, periodo):
    if not valores:
        return {}, {}
    tabla = pd.DataFrame.from_records(valores)
    # Agrupar con fechas ISO evita inferencias fuera del rango temporal de Pandas.
    tabla['periodo'] = [_inicio(v['fecha_evaluacion'], periodo).date().isoformat() for v in valores]
    fechas = {str(k): g for k, g in tabla.groupby('periodo', sort=False)}
    empresas = {int(k): g for k, g in tabla.groupby('id_empresa', sort=False)}
    return fechas, empresas


def _resumen_grupo(grupo, campo):
    return resumir_valores(grupo[campo].tolist() if grupo is not None else [])


def _resumen(valores, campo):
    return resumir_valores(v[campo] for v in valores)


def _evolucion(intervalos, fechas, campo):
    return [dict(**fila, resumen=_resumen_grupo(fechas.get(inicio.date().isoformat()), campo))
            for inicio, fila in intervalos]


def _comparacion(empresas, grupos_empresa, campo):
    return [dict(id_empresa=x['id_empresa'], razon_social=x['razon_social'],
        evaluaciones=x['evaluaciones'], trabajadores_unicos=x['trabajadores_unicos'],
        resumen=_resumen_grupo(grupos_empresa.get(x['id_empresa']), campo)) for x in empresas]


def _clinico(db, filtros, actor, tipo, periodo):
    corte = _corte()
    try:
        autorizar_actor(db, actor, RolNombre.MEDICO_OCUPACIONAL)
        f = _alcance(filtros, corte, tipo=tipo)
        _inicio(corte, periodo)
        conteos = repo.resumen_clinico(db, f, tipo=tipo)
        _verificar_muestra(conteos['evaluaciones'])
        valores = repo.valores_clinicos(db, f, tipo=tipo)
        periodos = repo.evolucion_clinica(db, f, tipo=tipo, periodo=periodo)
        empresas = repo.comparar_empresas(db, f, tipo=tipo)
        distribucion = repo.distribucion_imc(db, f) if tipo == IMC else []
    finally:
        db.rollback()
    total = conteos['evaluaciones']
    if len(valores) != total:
        raise AppError(500, 'No se pudo construir una muestra consistente', 'ERROR_INTERNO')
    base = dict(filtros=f, evaluaciones=total, trabajadores_unicos=conteos['trabajadores_unicos'])
    fechas, grupos_empresa = _grupos(valores, periodo)
    intervalos = list(_intervalos(f, periodo, periodos))

    if tipo == IMC:
        clases = [dict(**x, porcentaje=normalizar_json(x['cantidad'] / total * 100) if total else None)
                  for x in distribucion]
        return DashboardIMC(**base, peso_kg=_resumen(valores, 'peso_kg'), imc=_resumen(valores, 'imc'), clasificaciones=clases,
            evolucion_peso=_evolucion(intervalos, fechas, 'peso_kg'), evolucion_imc=_evolucion(intervalos, fechas, 'imc'),
            empresas_peso=_comparacion(empresas, grupos_empresa, 'peso_kg'), empresas_imc=_comparacion(empresas, grupos_empresa, 'imc'))
    return DashboardSaltoVertical(**base, altura_salto_cm=_resumen(valores, 'altura_salto_cm'),
        potencia_pico_w=_resumen(valores, 'potencia_pico_w'), evolucion_altura=_evolucion(intervalos, fechas, 'altura_salto_cm'),
        evolucion_potencia=_evolucion(intervalos, fechas, 'potencia_pico_w'), empresas_altura=_comparacion(empresas, grupos_empresa, 'altura_salto_cm'),
        empresas_potencia=_comparacion(empresas, grupos_empresa, 'potencia_pico_w'))


def imc(db: Session, filtros: DashboardFiltros, *, actor: Usuario, periodo='mes') -> DashboardIMC:
    return _clinico(db, filtros, actor, IMC, periodo)


def salto_vertical(db: Session, filtros: DashboardFiltros, *, actor: Usuario, periodo='mes') -> DashboardSaltoVertical:
    return _clinico(db, filtros, actor, SALTO, periodo)


def _extremo(serie, indice):
    return serie[indice] if serie else None


def _variacion(serie, campo):
    return calcular_variacion(serie[0][campo] if serie else None, serie[-1][campo] if serie else None)


def seguimiento(db: Session, id_trabajador: int, filtros: DashboardFiltros, *, actor: Usuario) -> SeguimientoIndividual:
    corte = _corte()
    try:
        autorizar_actor(db, actor, RolNombre.MEDICO_OCUPACIONAL)
        if filtros.id_trabajador not in (None, id_trabajador):
            raise _error('El filtro no corresponde al trabajador')
        if db.scalar(select(Trabajador.id_trabajador).where(Trabajador.id_trabajador == id_trabajador)) is None:
            raise AppError(404, 'El trabajador no fue encontrado', 'TRABAJADOR_NO_ENCONTRADO')
        f = _alcance(filtros.model_copy(update={'id_trabajador': id_trabajador}), corte, historial=True)
        _verificar_muestra(repo.resumen_evaluaciones(db, f)['evaluaciones'])
        serie_imc = repo.seguimiento_individual(db, f, tipo=IMC) if f.tipo_evaluacion in (None, IMC) else []
        serie_salto = repo.seguimiento_individual(db, f, tipo=SALTO) if f.tipo_evaluacion in (None, SALTO) else []
    finally:
        db.rollback()

    return SeguimientoIndividual(id_trabajador=id_trabajador, filtros=f, serie_imc=serie_imc, serie_salto=serie_salto,
        primera_imc=_extremo(serie_imc, 0), ultima_imc=_extremo(serie_imc, -1),
        primera_salto=_extremo(serie_salto, 0), ultima_salto=_extremo(serie_salto, -1),
        peso_imc=_variacion(serie_imc, 'peso_kg'), peso_salto=_variacion(serie_salto, 'peso_kg'),
        imc=_variacion(serie_imc, 'imc'), altura_salto=_variacion(serie_salto, 'altura_salto_cm'),
        potencia_pico=_variacion(serie_salto, 'potencia_pico_w'))
