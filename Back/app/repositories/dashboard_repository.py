"""Proyecciones estadísticas de solo lectura. El caller conserva la transacción."""
from datetime import datetime, time, timedelta

from sqlalchemy import DateTime, Select, and_, case, cast, func, select, true
from sqlalchemy.orm import Session

from app.models.clasificacion_imc import ClasificacionIMC
from app.models.empresa import Empresa
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.notificacion_correo import NotificacionCorreo
from app.models.tipo_evaluacion import TipoEvaluacion
from app.models.trabajador import Trabajador
from app.models.enums import EstadoNotificacion, TipoEvaluacionCodigo, TipoNotificacion
from app.schemas._common import fecha_mysql
from app.schemas.dashboard import DashboardFiltros


def _contar(condicion, nombre):
    return func.count(case((condicion, 1))).label(nombre)


def _una(db, consulta):
    with db.no_autoflush:
        return dict(db.execute(consulta).mappings().one())


def _filas(db, consulta):
    with db.no_autoflush:
        return [dict(fila) for fila in db.execute(consulta).mappings().all()]


def resumen_administrativo(db: Session, *, id_empresa: int | None = None) -> dict:
    empresas = select(_contar(Empresa.activo == 1, 'empresas_activas'),
                      _contar(Empresa.activo == 0, 'empresas_inactivas'))
    trabajadores = select(_contar(Trabajador.activo == 1, 'trabajadores_activos'),
        _contar(Trabajador.activo == 0, 'trabajadores_inactivos'),
        _contar(Trabajador.correo_verificado == 1, 'correos_verificados'),
        _contar(Trabajador.correo_verificado == 0, 'correos_no_verificados'))
    if id_empresa is not None:
        empresas = empresas.where(Empresa.id_empresa == id_empresa)
        trabajadores = trabajadores.where(Trabajador.id_empresa == id_empresa)
    e, t = empresas.subquery(), trabajadores.subquery()
    return _una(db, select(*e.c, *t.c).select_from(e.join(t, true())))


def _base(filtros, *, fecha=Evaluacion.fecha_evaluacion, tipo=None):
    if tipo is not None and filtros.tipo_evaluacion not in (None, tipo):
        raise ValueError('El tipo solicitado es incompatible con los filtros')
    consulta = select(Evaluacion.id_evaluacion, Evaluacion.id_trabajador, Evaluacion.id_tipo_evaluacion,
        Evaluacion.fecha_evaluacion, Evaluacion.fecha_registro, Trabajador.id_empresa,
        TipoEvaluacion.codigo.label('tipo_evaluacion')).join(
        Trabajador, Evaluacion.id_trabajador == Trabajador.id_trabajador).join(
        TipoEvaluacion, Evaluacion.id_tipo_evaluacion == TipoEvaluacion.id_tipo_evaluacion)
    for columna, valor in ((Trabajador.id_empresa, filtros.id_empresa),
                           (Evaluacion.id_trabajador, filtros.id_trabajador), (Trabajador.sexo, filtros.sexo),
                           (TipoEvaluacion.codigo, tipo or filtros.tipo_evaluacion)):
        if valor is not None:
            consulta = consulta.where(columna == valor)
    if filtros.desde is not None:
        consulta = consulta.where(fecha >= filtros.desde)
    if filtros.hasta is not None:
        consulta = consulta.where(fecha < filtros.hasta)
    return consulta


def _seleccion(filtros, *, tipo=None):
    consulta = _base(filtros, tipo=tipo)
    if filtros.modo == 'HISTORIAL':
        return consulta.cte('muestra')
    # Las dimensiones del trabajador son actuales e invariantes dentro de su partición.
    ordenadas = consulta.add_columns(func.row_number().over(
        partition_by=(Evaluacion.id_trabajador, Evaluacion.id_tipo_evaluacion),
        order_by=(Evaluacion.fecha_evaluacion.desc(), Evaluacion.id_evaluacion.desc()),
    ).label('posicion')).subquery()
    return select(*(c for c in ordenadas.c if c.key != 'posicion')).where(ordenadas.c.posicion == 1).cte('muestra')


def _conteos(muestra):
    return (func.count(muestra.c.id_evaluacion).label('evaluaciones'),
            func.count(func.distinct(muestra.c.id_trabajador)).label('trabajadores_unicos'))


def resumen_evaluaciones(db: Session, filtros: DashboardFiltros) -> dict:
    muestra = _seleccion(filtros)
    return _una(db, select(*_conteos(muestra)).select_from(muestra))


def evaluaciones_por_tipo(db: Session, filtros: DashboardFiltros) -> list[dict]:
    muestra = _seleccion(filtros)
    consulta = select(TipoEvaluacion.codigo.label('tipo_evaluacion'), *_conteos(muestra)).select_from(
        TipoEvaluacion).outerjoin(muestra, muestra.c.id_tipo_evaluacion == TipoEvaluacion.id_tipo_evaluacion)
    if filtros.tipo_evaluacion is not None:
        consulta = consulta.where(TipoEvaluacion.codigo == filtros.tipo_evaluacion)
    return _filas(db, consulta.group_by(TipoEvaluacion.codigo).order_by(TipoEvaluacion.codigo))


def _periodo(fecha, periodo):
    formatos = {'dia': '%Y-%m-%d', 'mes': '%Y-%m-01'}
    if periodo not in formatos:
        raise ValueError('Período permitido: dia o mes')
    return cast(func.date_format(fecha, formatos[periodo]), DateTime).label('periodo')


def evaluaciones_por_periodo(db: Session, filtros: DashboardFiltros, *, periodo: str = 'mes') -> list[dict]:
    muestra = _seleccion(filtros)
    grupo = _periodo(muestra.c.fecha_evaluacion, periodo)
    return _filas(db, select(grupo, *_conteos(muestra)).group_by(grupo).order_by(grupo))


def _clinica(filtros, tipo):
    tipo = TipoEvaluacionCodigo(tipo)
    modelo, nombres = {TipoEvaluacionCodigo.IMC: (EvaluacionIMC, ('peso_kg', 'imc')),
        TipoEvaluacionCodigo.SALTO_VERTICAL: (EvaluacionSaltoVertical, ('altura_salto_cm', 'potencia_pico_w'))}[tipo]
    muestra = _seleccion(filtros, tipo=tipo)
    fuente = muestra.join(modelo, modelo.id_evaluacion == muestra.c.id_evaluacion)
    return muestra, modelo, nombres, fuente


def valores_clinicos(db: Session, filtros: DashboardFiltros, *, tipo: TipoEvaluacionCodigo) -> list[dict]:
    muestra, modelo, nombres, fuente = _clinica(filtros, tipo)
    # Fecha/empresa permiten agrupar esa única muestra en NumPy/Pandas sin N+1.
    consulta = select(muestra.c.id_empresa, muestra.c.fecha_evaluacion,
        *(getattr(modelo, n) for n in nombres)).select_from(fuente).order_by(
        muestra.c.fecha_evaluacion, muestra.c.id_evaluacion)
    return _filas(db, consulta)


def _resumen_clinico(filtros, tipo):
    muestra, modelo, nombres, fuente = _clinica(filtros, tipo)
    medidas = [funcion(getattr(modelo, n)).label(f'{n}_{sufijo}') for n in nombres
               for funcion, sufijo in ((func.avg, 'promedio'), (func.min, 'minimo'), (func.max, 'maximo'))]
    return muestra, select(*_conteos(muestra), *medidas).select_from(fuente)


def resumen_clinico(db: Session, filtros: DashboardFiltros, *, tipo: TipoEvaluacionCodigo) -> dict:
    _, consulta = _resumen_clinico(filtros, tipo)
    return _una(db, consulta)


def evolucion_clinica(db: Session, filtros: DashboardFiltros, *, tipo: TipoEvaluacionCodigo,
                     periodo: str = 'mes') -> list[dict]:
    muestra, consulta = _resumen_clinico(filtros, tipo)
    grupo = _periodo(muestra.c.fecha_evaluacion, periodo)
    return _filas(db, consulta.add_columns(grupo).group_by(grupo).order_by(grupo))


def comparar_empresas(db: Session, filtros: DashboardFiltros, *, tipo: TipoEvaluacionCodigo) -> list[dict]:
    muestra, consulta = _resumen_clinico(filtros, tipo)
    consulta = consulta.join(Empresa, Empresa.id_empresa == muestra.c.id_empresa).add_columns(
        Empresa.id_empresa, Empresa.razon_social).group_by(Empresa.id_empresa, Empresa.razon_social)
    return _filas(db, consulta.order_by(Empresa.id_empresa))


def distribucion_imc(db: Session, filtros: DashboardFiltros) -> list[dict]:
    muestra, modelo, _, fuente = _clinica(filtros, TipoEvaluacionCodigo.IMC)
    conteos = select(modelo.id_clasificacion, func.count(muestra.c.id_evaluacion).label('cantidad')).select_from(
        fuente).group_by(modelo.id_clasificacion).subquery()
    consulta = select(ClasificacionIMC.id_clasificacion, ClasificacionIMC.nombre,
        func.coalesce(conteos.c.cantidad, 0).label('cantidad')).outerjoin(
        conteos, conteos.c.id_clasificacion == ClasificacionIMC.id_clasificacion).order_by(
        ClasificacionIMC.orden, ClasificacionIMC.id_clasificacion)
    return _filas(db, consulta)


def seguimiento_individual(db: Session, filtros: DashboardFiltros, *, tipo: TipoEvaluacionCodigo) -> list[dict]:
    if filtros.id_trabajador is None or filtros.modo != 'HISTORIAL':
        raise ValueError('Seguimiento exige trabajador explícito y modo HISTORIAL')
    muestra, modelo, nombres, fuente = _clinica(filtros, tipo)
    # peso está en ambas tablas; no traer autorización, observaciones ni alcances.
    campos = tuple(dict.fromkeys(('peso_kg', *nombres)))
    return _filas(db, select(muestra.c.id_evaluacion, muestra.c.fecha_evaluacion,
        *(getattr(modelo, n) for n in campos)).select_from(fuente).order_by(
        muestra.c.fecha_evaluacion, muestra.c.id_evaluacion))


def cumplimiento_notificaciones(db: Session, filtros: DashboardFiltros, *, fecha_corte: datetime,
                               elegibles: Select) -> dict:
    """El caller aporta SELECT de IDs con elegibilidad respaldada al registro."""
    fecha_mysql(fecha_corte)
    if filtros.modo != 'HISTORIAL' or not isinstance(elegibles, Select) or len(elegibles.selected_columns) != 1:
        raise ValueError('Cumplimiento exige HISTORIAL y SELECT de una columna de IDs elegibles')
    cohorte = _base(filtros, fecha=Evaluacion.fecha_registro).where(
        Evaluacion.fecha_registro <= fecha_corte).cte('cohorte')
    aceptadas = select(NotificacionCorreo.id_evaluacion,
        func.min(NotificacionCorreo.fecha_envio).label('fecha_aceptacion')).join(
        cohorte, cohorte.c.id_evaluacion == NotificacionCorreo.id_evaluacion).where(
        NotificacionCorreo.estado == EstadoNotificacion.ENVIADO,
        NotificacionCorreo.tipo.in_((TipoNotificacion.RESULTADO, TipoNotificacion.CORRECCION)),
        NotificacionCorreo.fecha_envio >= cohorte.c.fecha_registro,
        NotificacionCorreo.fecha_envio <= fecha_corte).group_by(NotificacionCorreo.id_evaluacion).cte('aceptadas')
    elegibilidad = elegibles.distinct().cte('elegibles')
    fuente = cohorte.outerjoin(aceptadas, aceptadas.c.id_evaluacion == cohorte.c.id_evaluacion).outerjoin(
        elegibilidad, elegibilidad.c[0] == cohorte.c.id_evaluacion)
    valida = elegibilidad.c[0].is_not(None)
    madura = cohorte.c.fecha_registro <= fecha_corte - timedelta(seconds=300)
    a_tiempo = and_(aceptadas.c.fecha_aceptacion.is_not(None),
        func.timediff(aceptadas.c.fecha_aceptacion, cohorte.c.fecha_registro) <= time(0, 5))
    return _una(db, select(func.count(cohorte.c.id_evaluacion).label('evaluaciones_registradas'),
        _contar(valida, 'evaluaciones_elegibles'), _contar(and_(valida, madura), 'plazo_vencido'),
        _contar(and_(valida, ~madura), 'plazo_abierto'),
        _contar(and_(valida, a_tiempo), 'notificadas_en_plazo'),
        _contar(and_(valida, ~madura, a_tiempo), 'notificadas_en_plazo_abierto'),
        _contar(and_(valida, madura, ~a_tiempo), 'incumplidas')).select_from(fuente))
