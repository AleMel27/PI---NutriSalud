from datetime import datetime

import pytest
from sqlalchemy.dialects.mysql import dialect

from app.repositories import autorizacion_salto_vertical_repository as repo


@pytest.mark.parametrize('bloquear', [False, True])
@pytest.mark.parametrize('observacion', [False, True])
def test_ultima_actual_y_proyeccion_privada(db, bloquear, observacion):
    repo.obtener_ultima(db, 7, hasta=datetime(2026, 12, 3, 12), bloquear=bloquear, incluir_observacion=observacion)
    consulta = db.scalar.call_args.args[0]
    sql = str(consulta.compile(dialect=dialect()))
    assert ('autorizacion_salto_vertical.observacion' in sql) is observacion
    assert sql.endswith('FOR UPDATE') is bloquear
    assert bool(consulta.get_execution_options().get('populate_existing')) is bloquear
    assert consulta._limit_clause.value == 1


@pytest.mark.parametrize('bloquear', [False, True])
def test_historial_actual_conserva_offset_y_limite(db, bloquear):
    repo.listar_historial(db, 7, offset=10, limit=5, bloquear=bloquear)
    consulta = db.scalars.call_args.args[0]
    assert str(consulta.compile(dialect=dialect())).endswith('FOR UPDATE') is bloquear
    assert bool(consulta.get_execution_options().get('populate_existing')) is bloquear
    assert consulta._offset_clause.value == 10 and consulta._limit_clause.value == 5
