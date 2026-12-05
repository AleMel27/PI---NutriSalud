from datetime import datetime, timezone

import pytest
from sqlalchemy import Select, select
from sqlalchemy.dialects import mysql
from sqlalchemy.sql import visitors
from sqlalchemy.sql.elements import TextClause

from app.models.evaluacion import Evaluacion
from app.repositories import dashboard_repository as repo
from app.schemas.dashboard import DashboardFiltros


F = DashboardFiltros
CORTE = datetime(2026, 12, 1, 12)
ELEGIBLES = select(Evaluacion.id_evaluacion)


def operaciones(filtros):
    return [
        (repo.resumen_administrativo, (), {'id_empresa': filtros.id_empresa}, True),
        (repo.resumen_evaluaciones, (filtros,), {}, True),
        (repo.evaluaciones_por_tipo, (filtros,), {}, False),
        (repo.evaluaciones_por_periodo, (filtros,), {'periodo': 'dia'}, False),
        (repo.valores_clinicos, (filtros,), {'tipo': 'IMC'}, False),
        (repo.resumen_clinico, (filtros,), {'tipo': 'IMC'}, True),
        (repo.evolucion_clinica, (filtros,), {'tipo': 'SALTO_VERTICAL'}, False),
        (repo.comparar_empresas, (filtros,), {'tipo': 'SALTO_VERTICAL'}, False),
        (repo.distribucion_imc, (filtros,), {}, False),
        (repo.seguimiento_individual, (filtros,), {'tipo': 'IMC'}, False),
        (repo.cumplimiento_notificaciones, (filtros,), {'fecha_corte': CORTE, 'elegibles': ELEGIBLES}, True),
    ]


@pytest.mark.parametrize('operacion', operaciones(F(id_empresa=1, id_trabajador=2)))
def test_solo_select_materializado_sin_autoflush(db, operacion):
    funcion, args, kwargs, unica = operacion
    fila = {'cantidad': 3}
    resultado = db.execute.return_value.mappings.return_value
    resultado.one.return_value = fila
    resultado.all.return_value = [fila]
    salida = funcion(db, *args, **kwargs)
    assert salida == (fila if unica else [fila])
    fila['cantidad'] = 9
    assert (salida if unica else salida[0])['cantidad'] == 3
    db.execute.assert_called_once()
    db.no_autoflush.__enter__.assert_called_once()
    consulta = db.execute.call_args.args[0]
    assert isinstance(consulta, Select)
    assert not any(isinstance(nodo, TextClause) for nodo in visitors.iterate(consulta))
    sql = str(consulta.compile(dialect=mysql.dialect())).lower()
    assert 'for update' not in sql
    assert not any(c in sql for c in ('observaciones', 'numero_documento', 'correo_destino', 'reserva_token'))


@pytest.mark.parametrize('modo', ['HISTORIAL', 'ULTIMA_EN_PERIODO', 'ULTIMA_HASTA_CORTE'])
@pytest.mark.parametrize('tipo', ['IMC', 'SALTO_VERTICAL'])
def test_seleccion_ventana_y_proyeccion(db, modo, tipo):
    filtros = F(id_empresa=1, id_trabajador=2, sexo='F', tipo_evaluacion=tipo,
                desde=CORTE if modo != 'ULTIMA_HASTA_CORTE' else None,
                hasta=CORTE, modo=modo)
    repo.valores_clinicos(db, filtros, tipo=tipo)
    consulta = db.execute.call_args.args[0]
    sql = str(consulta.compile(dialect=mysql.dialect(), compile_kwargs={'literal_binds': True}))
    assert ('row_number() OVER' in sql) == (modo != 'HISTORIAL')
    assert 'trabajador.sexo = \'F\'' in sql
    assert 'evaluacion.fecha_evaluacion <' in sql
    assert 'activo' not in sql
    assert set(consulta.selected_columns.keys()) == ({'id_empresa', 'fecha_evaluacion', 'peso_kg', 'imc'}
        if tipo == 'IMC' else {'id_empresa', 'fecha_evaluacion', 'altura_salto_cm', 'potencia_pico_w'})
    if modo != 'HISTORIAL':
        assert 'PARTITION BY evaluacion.id_trabajador, evaluacion.id_tipo_evaluacion' in sql
        assert 'evaluacion.fecha_evaluacion DESC, evaluacion.id_evaluacion DESC' in sql
        assert sql.index('row_number()') < sql.index('JOIN evaluacion_imc' if tipo == 'IMC' else 'JOIN evaluacion_salto_vertical')


@pytest.mark.parametrize('funcion', [repo.valores_clinicos, repo.resumen_clinico,
    repo.evolucion_clinica, repo.comparar_empresas, repo.seguimiento_individual])
def test_tipo_incompatible_no_se_omite(db, funcion):
    with pytest.raises(ValueError, match='incompatible'):
        funcion(db, F(id_trabajador=1, tipo_evaluacion='SALTO_VERTICAL'), tipo='IMC')
    db.execute.assert_not_called()


@pytest.mark.parametrize('funcion', [repo.evaluaciones_por_periodo, repo.evolucion_clinica])
def test_periodo_invalido(db, funcion):
    kwargs = {'tipo': 'IMC'} if funcion == repo.evolucion_clinica else {}
    with pytest.raises(ValueError, match='Período'):
        funcion(db, F(), periodo='semana', **kwargs)
    db.execute.assert_not_called()


@pytest.mark.parametrize('filtros', [F(), F(id_trabajador=1, modo='ULTIMA_EN_PERIODO')])
def test_seguimiento_exige_historial_y_trabajador(db, filtros):
    with pytest.raises(ValueError, match='Seguimiento'):
        repo.seguimiento_individual(db, filtros, tipo='IMC')
    db.execute.assert_not_called()


@pytest.mark.parametrize('filtros,elegibles', [
    (F(modo='ULTIMA_EN_PERIODO'), ELEGIBLES), (F(), None),
    (F(), select(Evaluacion.id_evaluacion, Evaluacion.fecha_registro)),
])
def test_cumplimiento_exige_cohorte_y_evidencia(db, filtros, elegibles):
    with pytest.raises(ValueError, match='Cumplimiento'):
        repo.cumplimiento_notificaciones(db, filtros, fecha_corte=CORTE, elegibles=elegibles)
    db.execute.assert_not_called()


def test_fecha_corte_no_admite_zona(db):
    with pytest.raises(ValueError):
        repo.cumplimiento_notificaciones(db, F(), fecha_corte=CORTE.replace(tzinfo=timezone.utc), elegibles=ELEGIBLES)
    db.execute.assert_not_called()


def test_tipo_desconocido(db):
    with pytest.raises(ValueError):
        repo.valores_clinicos(db, F(), tipo='OTRO')
    db.execute.assert_not_called()


def test_distribucion_rechaza_tipo_incompatible(db):
    with pytest.raises(ValueError):
        repo.distribucion_imc(db, F(tipo_evaluacion='SALTO_VERTICAL'))


def test_sin_alcance_administrativo_ni_filtros_temporales(db):
    repo.resumen_administrativo(db)
    consulta = db.execute.call_args.args[0]
    assert 'WHERE' not in str(consulta)
    assert 'evaluacion' not in str(consulta)


def test_tipo_filtrado_catalogo_y_muestra(db):
    repo.evaluaciones_por_tipo(db, F(tipo_evaluacion='IMC'))
    sql = str(db.execute.call_args.args[0].compile(dialect=mysql.dialect(), compile_kwargs={'literal_binds': True}))
    assert sql.count("tipo_evaluacion.codigo = 'IMC'") == 2


def test_error_sql_se_propaga_sin_controlar_transaccion(db):
    db.execute.side_effect = RuntimeError('fallo simulado')
    with pytest.raises(RuntimeError, match='simulado'):
        repo.resumen_evaluaciones(db, F())
    db.no_autoflush.__exit__.assert_called_once()
