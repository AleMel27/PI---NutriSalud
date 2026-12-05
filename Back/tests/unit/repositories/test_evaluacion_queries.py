import pytest
from sqlalchemy.dialects.mysql import dialect

from app.repositories import evaluacion_repository as base, evaluacion_imc_repository as imc, evaluacion_salto_vertical_repository as salto


@pytest.mark.parametrize('repo', [imc, salto])
@pytest.mark.parametrize('bloquear', [False, True])
@pytest.mark.parametrize('observaciones', [False, True])
def test_detalle_actual_y_observaciones_diferidas(db, repo, bloquear, observaciones):
    repo.buscar_por_evaluacion(db, 7, bloquear=bloquear, incluir_observaciones=observaciones)
    consulta = db.scalar.call_args.args[0]
    mysql = dialect()
    mysql.supports_for_update_of = True
    sql = str(consulta.compile(dialect=mysql))
    assert ('observaciones' in sql) is observaciones
    assert ('FOR UPDATE OF' in sql) is bloquear
    assert bool(consulta.get_execution_options().get('populate_existing')) is bloquear


@pytest.mark.parametrize('observaciones', [False, True])
def test_cabecera_lectura_actual_respeta_privacidad(db, observaciones):
    base.buscar_por_id(db, 7, bloquear=True, incluir_observaciones=observaciones)
    consulta = db.scalar.call_args.args[0]
    sql = str(consulta.compile(dialect=dialect()))
    assert sql.endswith('FOR UPDATE')
    assert ('observaciones' in sql) is observaciones
    assert consulta.get_execution_options()['populate_existing'] is True


def test_listado_y_conteo_restringen_mismo_propietario(db):
    base.listar(db, id_usuario_registro=9, incluir_observaciones=False)
    listado = db.scalars.call_args.args[0]
    base.contar(db, id_usuario_registro=9)
    conteo = db.scalar.call_args.args[0]
    assert listado.whereclause.compare(conteo.whereclause)
    assert listado.compile().params['id_usuario_registro_1'] == 9
    assert 'observaciones' not in str(listado.compile(dialect=dialect()))
