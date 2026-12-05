from datetime import datetime, timedelta

import pytest
from sqlalchemy import and_
from sqlalchemy.dialects.mysql import dialect

from app.models.enums import EstadoVerificacionCorreo
from app.models.usuario import Usuario
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import usuario_repository, verificacion_correo_repository as repository


def test_autorizacion_lee_rol_actual_bloqueando_solo_usuario(db):
    usuario_repository.buscar_para_autorizacion(db, 7)
    consulta = db.scalar.call_args.args[0]
    mysql = dialect()
    mysql.supports_for_update_of = True
    sql = str(consulta.compile(dialect=mysql))
    assert "JOIN rol" in sql and sql.endswith("FOR UPDATE OF usuario")
    assert "password_hash" not in sql
    assert consulta.get_execution_options()["populate_existing"] is True
    assert consulta.whereclause.compare(Usuario.id_usuario == 7)


@pytest.mark.parametrize("bloquear", [False, True])
def test_ultima_bloqueante_conserva_filtros_y_orden(db, bloquear):
    repository.obtener_ultima(db, 7, bloquear=bloquear)
    consulta = db.scalar.call_args.args[0]
    assert consulta.whereclause.compare(VerificacionCorreo.id_trabajador == 7)
    assert consulta._limit_clause.value == 1
    assert bool(consulta.get_execution_options().get("populate_existing")) is bloquear
    assert str(consulta.compile(dialect=dialect())).endswith("FOR UPDATE") is bloquear


def test_periodo_actual_acotado_proyecta_solo_claves_sin_filtrar_correo_o_estado(db):
    desde = datetime(2026, 11, 29, 12)
    hasta = desde + timedelta(hours=1)
    db.scalars.return_value.all.return_value = [1, 2]
    assert repository.listar_ids_en_periodo(db, 7, desde, hasta, 5) == [1, 2]
    consulta = db.scalars.call_args.args[0]
    assert list(consulta.selected_columns.keys()) == ["id_verificacion"]
    assert consulta.whereclause.compare(and_(VerificacionCorreo.id_trabajador == 7,
        VerificacionCorreo.fecha_creacion >= desde, VerificacionCorreo.fecha_creacion < hasta))
    assert consulta._limit_clause.value == 5
    assert str(consulta.compile(dialect=dialect())).endswith("FOR UPDATE")


def test_cancelacion_de_todos_los_pendientes_del_trabajador(db):
    db.scalars.return_value.all.return_value = [1, 2]
    db.execute.return_value.rowcount = 2
    assert repository.cancelar_pendientes(db, 7) == 2
    consulta = db.scalars.call_args.args[0]
    assert consulta.whereclause.compare(and_(VerificacionCorreo.id_trabajador == 7,
                                             VerificacionCorreo.estado == EstadoVerificacionCorreo.PENDIENTE))
    assert str(consulta).endswith("FOR UPDATE")
    assert db.execute.call_args.args[0].get_execution_options()["synchronize_session"] == "evaluate"


def test_cancelacion_vacia_no_ejecuta_update(db):
    db.scalars.return_value.all.return_value = []
    assert repository.cancelar_pendientes(db, 7) == 0
    db.execute.assert_not_called()
