"""MySQL real, solo sintéticos propios; las protecciones globales permanecen activas."""
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import with_loader_criteria

from app.models.empresa import Empresa
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.notificacion_correo import NotificacionCorreo
from app.models.trabajador import Trabajador
from app.repositories import dashboard_repository as repo
from app.schemas.dashboard import CumplimientoNotificaciones, DashboardFiltros, MedicionIMC, MedicionSalto
from tests.integration.datos import autorizacion


INICIO = datetime(2081, 2, 1)
FIN = INICIO + timedelta(days=10)
CORTE = INICIO + timedelta(hours=12)


def trabajador(db, empresa, *, activo=1, verificado=0, sexo='F'):
    marca = uuid4().hex[:15]
    fila = Trabajador(id_empresa=empresa.id_empresa, tipo_documento='PASAPORTE', numero_documento=marca,
        nombres='Sintético dashboard', apellidos=marca, fecha_nacimiento=date(1990, 1, 1), sexo=sexo,
        correo=marca+'@example.com', activo=activo, correo_verificado=verificado,
        fecha_verificacion_correo=INICIO if verificado else None)
    db.add(fila)
    db.flush()
    return fila


def medicion(db, datos, persona, fecha, *, tipo='IMC', valor=70, segundo=22, registro=None,
             clase=None, decision=None, detalle=True):
    fila = Evaluacion(id_trabajador=persona.id_trabajador, id_usuario_registro=datos.usuario.id_usuario,
        id_tipo_evaluacion=datos.catalogos.imc if tipo == 'IMC' else datos.catalogos.salto,
        fecha_evaluacion=fecha, fecha_registro=registro or INICIO,
        observaciones='PRIVADO: nunca proyectar')
    db.add(fila)
    db.flush()
    if detalle:
        if tipo == 'IMC':
            db.add(EvaluacionIMC(id_evaluacion=fila.id_evaluacion, peso_kg=Decimal(str(valor)), talla_m=Decimal('1.75'),
                imc=Decimal(str(segundo)), id_clasificacion=clase or datos.catalogos.clases[0]))
        else:
            db.add(EvaluacionSaltoVertical(id_evaluacion=fila.id_evaluacion, id_autorizacion=decision.id_autorizacion,
                peso_kg=70, alcance_pie_cm=200, alcance_salto_cm=200+valor,
                altura_salto_cm=valor, potencia_pico_w=segundo))
        db.flush()
    return fila


@pytest.fixture
def muestra(db, datos):
    otra = Empresa(ruc=str(uuid4().int % 10**11).zfill(11), razon_social='Sintética inactiva', activo=0)
    db.add(otra)
    db.flush()
    a = datos.trabajador
    a.correo_verificado, a.fecha_verificacion_correo = 1, INICIO
    b = trabajador(db, datos.empresa, activo=0, sexo='M')
    c = trabajador(db, otra, activo=0, verificado=1)
    d = trabajador(db, datos.empresa, sexo='M')
    decision = autorizacion(db, datos)
    filas = []
    for dia, peso, imc in [(-1, 60, 20), (0, 70, 22), (1, 80, 24), (1, 90, 26), (10, 100, 28)]:
        filas.append(medicion(db, datos, a, INICIO+timedelta(days=dia), valor=peso, segundo=imc))
    filas.append(medicion(db, datos, b, INICIO+timedelta(days=2), valor=100, segundo=30,
                         clase=datos.catalogos.clases[1]))
    filas.append(medicion(db, datos, c, INICIO+timedelta(days=3), valor=110, segundo=35))
    for persona, dia, altura, potencia in [(a, 0, 50, 4000), (b, 3, 40, 3000), (c, 4, 60, 5000)]:
        filas.append(medicion(db, datos, persona, INICIO+timedelta(days=dia), tipo='SALTO_VERTICAL',
                             valor=altura, segundo=potencia, decision=decision))
    # La última histórica no tiene desde: aislar IDs propios, sin borrar sintéticos
    # confirmados por pruebas anteriores ni depender de que TEST esté vacía.
    ids = [p.id_trabajador for p in (a, b, c, d)]
    def aislar(operacion):
        if operacion.is_select:
            operacion.statement = operacion.statement.options(with_loader_criteria(
                Evaluacion, Evaluacion.id_trabajador.in_(ids), include_aliases=True))
    event.listen(db, 'do_orm_execute', aislar)
    try:
        yield SimpleNamespace(a=a, b=b, c=c, d=d, otra=otra, filas=filas, datos=datos)
    finally:
        event.remove(db, 'do_orm_execute', aislar)


def filtros(**cambios):
    return DashboardFiltros(**({'desde': INICIO, 'hasta': FIN} | cambios))


@pytest.fixture
def sentencias(motor_pruebas):
    medidas = []
    def registrar(conn, cursor, statement, parameters, context, executemany):
        if context.compiled is not None and context.compiled.statement.is_select:
            medidas.append((statement, parameters))
    event.listen(motor_pruebas, 'before_cursor_execute', registrar)
    try:
        yield medidas
    finally:
        event.remove(motor_pruebas, 'before_cursor_execute', registrar)


def test_administrativos_no_multiplican_ni_excluyen_inactivos(db, muestra):
    r = repo.resumen_administrativo(db, id_empresa=muestra.datos.empresa.id_empresa)
    assert r == dict(empresas_activas=1, empresas_inactivas=0, trabajadores_activos=2,
                    trabajadores_inactivos=1, correos_verificados=1, correos_no_verificados=2)
    assert repo.resumen_administrativo(db, id_empresa=muestra.otra.id_empresa) == dict(
        empresas_activas=0, empresas_inactivas=1, trabajadores_activos=0,
        trabajadores_inactivos=1, correos_verificados=1, correos_no_verificados=0)
    assert not any(repo.resumen_administrativo(db, id_empresa=4294967295).values())


@pytest.mark.parametrize('cambios,evaluaciones,personas', [
    ({}, 8, 3), ({'sexo': 'F'}, 6, 2), ({'sexo': 'M'}, 2, 1),
    ({'tipo_evaluacion': 'IMC'}, 5, 3), ({'tipo_evaluacion': 'SALTO_VERTICAL'}, 3, 3),
    ({'desde': INICIO, 'hasta': INICIO}, 0, 0),
    ({'desde': INICIO+timedelta(days=1), 'hasta': INICIO+timedelta(days=2)}, 2, 1),
])
def test_historial_filtros_y_limites(db, muestra, cambios, evaluaciones, personas):
    assert repo.resumen_evaluaciones(db, filtros(**cambios)) == {
        'evaluaciones': evaluaciones, 'trabajadores_unicos': personas}


def test_empresa_trabajador_y_filtros_combinados(db, muestra):
    f = filtros(id_empresa=muestra.datos.empresa.id_empresa, id_trabajador=muestra.a.id_trabajador,
                sexo='F', tipo_evaluacion='IMC')
    assert repo.resumen_evaluaciones(db, f) == {'evaluaciones': 3, 'trabajadores_unicos': 1}
    assert repo.resumen_evaluaciones(db, filtros(id_empresa=muestra.otra.id_empresa,
        id_trabajador=muestra.a.id_trabajador))['evaluaciones'] == 0
    assert repo.resumen_evaluaciones(db, filtros(id_trabajador=muestra.d.id_trabajador))['evaluaciones'] == 0


@pytest.mark.parametrize('modo,cantidad,pesos', [
    ('HISTORIAL', 5, [70, 80, 90, 100, 110]),
    ('ULTIMA_EN_PERIODO', 3, [90, 100, 110]),
    ('ULTIMA_HASTA_CORTE', 3, [90, 100, 110]),
])
def test_ultimas_con_empate_y_historico_inactivo(db, muestra, modo, cantidad, pesos):
    f = filtros(modo=modo, desde=None if modo == 'ULTIMA_HASTA_CORTE' else INICIO)
    valores = repo.valores_clinicos(db, f, tipo='IMC')
    assert [r['peso_kg'] for r in valores] == list(map(Decimal, pesos))
    assert repo.resumen_clinico(db, f, tipo='IMC')['evaluaciones'] == cantidad
    assert repo.resumen_evaluaciones(db, f)['evaluaciones'] == (8 if modo == 'HISTORIAL' else 6)


def test_ultima_historica_distinta_de_ultima_en_periodo(db, muestra):
    comun = dict(id_trabajador=muestra.a.id_trabajador, tipo_evaluacion='IMC', hasta=INICIO)
    assert repo.resumen_evaluaciones(db, filtros(**comun, desde=INICIO, modo='ULTIMA_EN_PERIODO'))['evaluaciones'] == 0
    assert repo.resumen_evaluaciones(db, filtros(**comun, desde=None, modo='ULTIMA_HASTA_CORTE'))['evaluaciones'] == 1


def test_seleccionar_cabecera_antes_de_detalle_sin_retroceso(db, muestra):
    medicion(db, muestra.datos, muestra.a, INICIO+timedelta(days=5), detalle=False)
    f = filtros(id_trabajador=muestra.a.id_trabajador, modo='ULTIMA_EN_PERIODO')
    assert repo.resumen_evaluaciones(db, f)['evaluaciones'] == 2
    assert repo.valores_clinicos(db, f, tipo='IMC') == []


def test_catalogo_tipo_y_periodos_vacios(db, muestra):
    por_tipo = {r['tipo_evaluacion']: r for r in repo.evaluaciones_por_tipo(db, filtros())}
    assert (por_tipo['IMC']['evaluaciones'], por_tipo['SALTO_VERTICAL']['evaluaciones']) == (5, 3)
    vacio = filtros(desde=FIN, hasta=FIN)
    assert all(r['evaluaciones'] == 0 for r in repo.evaluaciones_por_tipo(db, vacio))
    assert repo.evaluaciones_por_periodo(db, vacio) == []
    assert repo.evaluaciones_por_periodo(db, filtros()) == [dict(
        periodo=INICIO, evaluaciones=8, trabajadores_unicos=3)]
    dias = repo.evaluaciones_por_periodo(db, filtros(), periodo='dia')
    assert [r['evaluaciones'] for r in dias] == [2, 2, 1, 2, 1]
    assert [r['periodo'] for r in dias] == [INICIO+timedelta(days=i) for i in range(5)]


@pytest.mark.parametrize('tipo,cantidad,variable,promedio,minimo,maximo', [
    ('IMC', 5, 'peso_kg', 90, 70, 110), ('SALTO_VERTICAL', 3, 'altura_salto_cm', 50, 40, 60),
])
def test_resumenes_evolucion_empresas_y_muestras(db, muestra, tipo, cantidad, variable, promedio, minimo, maximo):
    r = repo.resumen_clinico(db, filtros(), tipo=tipo)
    assert (r['evaluaciones'], r['trabajadores_unicos']) == (cantidad, 3)
    assert (r[variable+'_promedio'], r[variable+'_minimo'], r[variable+'_maximo']) == (promedio, minimo, maximo)
    evolucion = repo.evolucion_clinica(db, filtros(), tipo=tipo)
    assert len(evolucion) == 1 and evolucion[0]['periodo'] == INICIO
    assert evolucion[0]['evaluaciones'] == cantidad
    empresas = repo.comparar_empresas(db, filtros(), tipo=tipo)
    assert [r['evaluaciones'] for r in empresas] == ([4, 1] if tipo == 'IMC' else [2, 1])
    assert empresas[1]['razon_social'] == muestra.otra.razon_social
    vacio = repo.resumen_clinico(db, filtros(desde=FIN, hasta=FIN), tipo=tipo)
    assert vacio['evaluaciones'] == vacio['trabajadores_unicos'] == 0
    assert all(v is None for k, v in vacio.items() if k not in ('evaluaciones', 'trabajadores_unicos'))


def test_distribucion_incluye_ceros_y_clasificacion_persistida(db, muestra):
    clases = muestra.datos.catalogos.clases
    r = {f['id_clasificacion']: f['cantidad'] for f in repo.distribucion_imc(db, filtros())}
    assert (r[clases[0]], r[clases[1]]) == (4, 1)
    solo = filtros(id_trabajador=muestra.a.id_trabajador)
    assert {f['id_clasificacion']: f['cantidad'] for f in repo.distribucion_imc(db, solo)}[clases[1]] == 0
    assert all(f['cantidad'] == 0 for f in repo.distribucion_imc(db, filtros(desde=FIN, hasta=FIN)))


@pytest.mark.parametrize('tipo,contrato,cantidad', [('IMC', MedicionIMC, 3), ('SALTO_VERTICAL', MedicionSalto, 1)])
def test_seguimiento_minimo_ordenado_materializado(db, muestra, tipo, contrato, cantidad, sentencias):
    sentencias.clear()
    filas = repo.seguimiento_individual(db, filtros(id_trabajador=muestra.a.id_trabajador), tipo=tipo)
    assert len(sentencias) == 1 and len(filas) == cantidad
    assert [(f['fecha_evaluacion'], f['id_evaluacion']) for f in filas] == sorted(
        (f['fecha_evaluacion'], f['id_evaluacion']) for f in filas)
    assert all(set(f) == set(contrato.model_fields) for f in filas)
    db.rollback()
    assert all(contrato.model_validate(f).model_dump()['id_evaluacion'] == f['id_evaluacion'] for f in filas)
    assert len(sentencias) == 1


@pytest.fixture
def cohorte(db, datos):
    # edad (segundos), aceptación relativa al registro o None. Último registro posterior al corte.
    casos = [(600, 299), (600, 300), (600, 301), (300, 300), (299, 100), (299, None),
             (600, None), (600, 800), (600, -1), (0, 0), (-1, None), (600, 10)]
    filas = []
    for edad, demora in casos:
        reg = CORTE-timedelta(seconds=edad)
        e = medicion(db, datos, datos.trabajador, INICIO-timedelta(days=10), registro=reg)
        filas.append(e)
        if demora is not None:
            db.add(NotificacionCorreo(id_evaluacion=e.id_evaluacion, correo_destino='sintetico@example.com',
                asunto='Sintético', tipo='RESULTADO', estado='ENVIADO', intentos=1,
                fecha_envio=reg+timedelta(seconds=demora)))
    # Duplicación + corrección: una evaluación, primera aceptación válida; INCIERTO sin aceptación no cumple.
    db.add_all([NotificacionCorreo(id_evaluacion=filas[0].id_evaluacion, correo_destino='sintetico@example.com',
        asunto='Sintético', tipo='CORRECCION', estado='ENVIADO', intentos=1, fecha_envio=CORTE),
        NotificacionCorreo(id_evaluacion=filas[6].id_evaluacion, correo_destino='sintetico@example.com',
        asunto='Sintético', tipo='RESULTADO', estado='ERROR', tipo_error='INCIERTO', intentos=1)])
    db.flush()
    ids = [f.id_evaluacion for f in filas[:-1]]  # Caso12 no elegible, aunque tenga envío.
    return filas, select(Evaluacion.id_evaluacion).where(Evaluacion.id_evaluacion.in_(ids))


def test_cumplimiento_limites_cohortes_duplicados_y_corte(db, datos, cohorte):
    filas, elegibles = cohorte
    f = DashboardFiltros(id_trabajador=datos.trabajador.id_trabajador, desde=INICIO, hasta=FIN)
    r = repo.cumplimiento_notificaciones(db, f, fecha_corte=CORTE, elegibles=elegibles)
    assert r == dict(evaluaciones_registradas=11, evaluaciones_elegibles=10, plazo_vencido=7,
        plazo_abierto=3, notificadas_en_plazo=5, notificadas_en_plazo_abierto=2, incumplidas=4)
    assert all(type(n) is int for n in r.values())
    assert CumplimientoNotificaciones(**r, porcentaje_cumplimiento=42.86).incumplidas == 4
    assert repo.resumen_evaluaciones(db, f)['evaluaciones'] == 0  # Otra fecha operacional.
    # Los flags actuales no reconstruyen la elegibilidad histórica.
    datos.trabajador.activo = datos.empresa.activo = 0
    db.flush()
    assert repo.cumplimiento_notificaciones(db, f, fecha_corte=CORTE, elegibles=elegibles) == r


def test_cumplimiento_correccion_unica_elegibles_duplicados_vacio(db, datos, cohorte):
    filas, elegibles = cohorte
    primero = filas[0]
    # CORRECCION puede acreditar la primera aceptación; DISTINCT evita duplicar elegibles.
    db.add(NotificacionCorreo(id_evaluacion=filas[6].id_evaluacion, correo_destino='sintetico@example.com',
        asunto='Sintético', tipo='CORRECCION', estado='ENVIADO', fecha_envio=filas[6].fecha_registro+timedelta(seconds=300)))
    db.flush()
    repetidos = select(NotificacionCorreo.id_evaluacion).where(NotificacionCorreo.id_evaluacion == primero.id_evaluacion)
    f = DashboardFiltros(id_trabajador=datos.trabajador.id_trabajador, desde=INICIO, hasta=FIN)
    r = repo.cumplimiento_notificaciones(db, f, fecha_corte=CORTE, elegibles=repetidos)
    assert r['evaluaciones_elegibles'] == r['notificadas_en_plazo'] == r['plazo_vencido'] == 1
    assert r['incumplidas'] == 0
    r = repo.cumplimiento_notificaciones(db, f, fecha_corte=CORTE, elegibles=elegibles)
    assert r['incumplidas'] == 3 and r['notificadas_en_plazo'] == 6
    vacio = DashboardFiltros(id_trabajador=datos.trabajador.id_trabajador, desde=CORTE, hasta=CORTE)
    assert not any(repo.cumplimiento_notificaciones(db, vacio, fecha_corte=CORTE, elegibles=elegibles).values())


def test_consulta_no_dispara_autoflush_ni_cierra_sesion(db, datos):
    db.autoflush = True
    pendiente = Empresa(ruc=str(uuid4().int % 10**11).zfill(11), razon_social='Pendiente sin flush')
    db.add(pendiente)
    repo.resumen_administrativo(db, id_empresa=datos.empresa.id_empresa)
    assert pendiente.id_empresa is None and pendiente in db.new and db.is_active


def test_cumplimiento_reciente_en_limite_datetime_sin_desbordar_plazo(db, datos):
    corte = datetime(9999, 12, 31, 23, 59, 59)
    registro = corte-timedelta(seconds=60)
    e = medicion(db, datos, datos.trabajador, registro, registro=registro)
    db.add(NotificacionCorreo(id_evaluacion=e.id_evaluacion, correo_destino='sintetico@example.com',
        asunto='Sintético', tipo='RESULTADO', estado='ENVIADO', fecha_envio=corte))
    db.flush()
    f = DashboardFiltros(id_trabajador=datos.trabajador.id_trabajador, desde=registro)
    r = repo.cumplimiento_notificaciones(db, f, fecha_corte=corte,
        elegibles=select(Evaluacion.id_evaluacion).where(Evaluacion.id_evaluacion == e.id_evaluacion))
    assert r == dict(evaluaciones_registradas=1, evaluaciones_elegibles=1, plazo_vencido=0,
        plazo_abierto=1, notificadas_en_plazo=1, notificadas_en_plazo_abierto=1, incumplidas=0)


def test_select_constante_y_explain_volumen(db, datos, sentencias):
    personas = [trabajador(db, datos.empresa, sexo='M' if i % 2 else 'F') for i in range(40)]
    for p in personas:
        for i in range(25):
            e = medicion(db, datos, p, INICIO+timedelta(hours=i), valor=60+i, segundo=20+i/10)
            if i % 5 == 0:
                db.add(NotificacionCorreo(id_evaluacion=e.id_evaluacion, correo_destino='sintetico@example.com',
                    asunto='Sintético', estado='ENVIADO', tipo='RESULTADO', fecha_envio=INICIO+timedelta(seconds=300)))
    db.flush()
    f = filtros(id_empresa=datos.empresa.id_empresa)
    ultimas = filtros(id_empresa=datos.empresa.id_empresa, modo='ULTIMA_EN_PERIODO')
    elegibles = select(Evaluacion.id_evaluacion).where(Evaluacion.id_trabajador.in_([p.id_trabajador for p in personas]))
    operaciones = {
        'administracion': lambda: repo.resumen_administrativo(db, id_empresa=datos.empresa.id_empresa),
        'historial': lambda: repo.resumen_evaluaciones(db, f),
        'tipos': lambda: repo.evaluaciones_por_tipo(db, f),
        'periodos': lambda: repo.evaluaciones_por_periodo(db, f),
        'ultimas': lambda: repo.valores_clinicos(db, ultimas, tipo='IMC'),
        'valores': lambda: repo.valores_clinicos(db, f, tipo='IMC'),
        'resumen': lambda: repo.resumen_clinico(db, f, tipo='IMC'),
        'evolucion': lambda: repo.evolucion_clinica(db, f, tipo='IMC'),
        'empresas': lambda: repo.comparar_empresas(db, f, tipo='IMC'),
        'clasificaciones': lambda: repo.distribucion_imc(db, f),
        'seguimiento': lambda: repo.seguimiento_individual(db, filtros(id_trabajador=personas[0].id_trabajador), tipo='IMC'),
        'cumplimiento': lambda: repo.cumplimiento_notificaciones(db, f, fecha_corte=CORTE, elegibles=elegibles),
    }
    planes = {}
    for nombre, operacion in operaciones.items():
        sentencias.clear()
        resultado = operacion()
        assert len(sentencias) == 1, nombre  # Incluye consultas WITH/CTE.
        sql, parametros = sentencias[0]
        # SQL diagnóstico, nunca consulta funcional del repository ni DDL.
        plan = json.loads(db.connection().exec_driver_sql('EXPLAIN FORMAT=JSON '+sql, parametros).scalar_one())
        tablas, indicadores = [], set()
        def resumir(nodo):
            if isinstance(nodo, dict):
                if 'table_name' in nodo:
                    tablas.append({k: nodo[k] for k in ('table_name', 'access_type', 'key', 'rows_examined_per_scan') if k in nodo})
                for k, v in nodo.items():
                    if k in ('using_filesort', 'using_temporary_table') and v is True:
                        indicadores.add(k)
                    resumir(v)
            elif isinstance(nodo, list):
                for v in nodo:
                    resumir(v)
        resumir(plan)
        planes[nombre] = dict(selects=1, tablas=tablas, operaciones=sorted(indicadores))
        if nombre == 'historial':
            assert resultado == {'evaluaciones': 1000, 'trabajadores_unicos': 40}
        elif nombre == 'ultimas':
            assert len(resultado) == 40
        elif nombre == 'cumplimiento':
            assert resultado['evaluaciones_elegibles'] == 1000
            assert resultado['notificadas_en_plazo'] == 200
    Path('.pytest_cache/nutri-dashboard-repo-explain.json').write_text(json.dumps(
        {'muestra': {'trabajadores': 40, 'evaluaciones': 1000, 'notificaciones': 200}, 'planes': planes}, indent=2))
