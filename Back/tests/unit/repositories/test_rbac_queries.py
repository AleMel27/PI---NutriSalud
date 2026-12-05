from unittest.mock import Mock

import pytest
from sqlalchemy.dialects.mysql import dialect
from sqlalchemy.orm import Session

from app.repositories import rol_repository, usuario_repository


@pytest.mark.parametrize("bloquear", [False, True])
def test_rol_bloqueante_preserva_consulta_normal(bloquear):
    db = Mock(spec=Session)
    assert rol_repository.buscar_por_nombre(db, "ADMINISTRADOR", bloquear=bloquear) is db.scalar.return_value
    consulta = db.scalar.call_args.args[0]
    assert str(consulta.compile(dialect=dialect())).endswith("FOR UPDATE") is bloquear
    assert bool(consulta.get_execution_options().get("populate_existing")) is bloquear
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_autenticacion_carga_rol_y_no_selecciona_hash():
    db = Mock(spec=Session)
    assert usuario_repository.buscar_para_autenticacion(db, 7) is db.scalar.return_value
    consulta = db.scalar.call_args.args[0]
    sql = str(consulta.compile(dialect=dialect()))
    assert "JOIN rol" in sql and "password_hash" not in sql
    assert consulta.get_execution_options()["populate_existing"] is True


def test_busqueda_bloqueante_actualiza_identity_map():
    db = Mock(spec=Session)
    assert usuario_repository.buscar_por_id(db, 7, bloquear=True) is db.get.return_value
    opciones = db.get.call_args.kwargs
    assert opciones["with_for_update"] is True and opciones["populate_existing"] is True
    assert len(opciones["options"]) == 1


def test_otro_administrador_solo_recupera_un_id_con_bloqueo():
    db = Mock(spec=Session)
    assert usuario_repository.buscar_otro_administrador_activo(db, 9, 7) is db.scalar.return_value
    consulta = db.scalar.call_args.args[0]
    assert list(consulta.selected_columns.keys()) == ["id_usuario"]
    sql = str(consulta.compile(dialect=dialect()))
    assert "LIMIT" in sql and sql.endswith("FOR UPDATE")
    assert "password_hash" not in sql
    db.close.assert_not_called()
