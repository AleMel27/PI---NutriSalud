from datetime import datetime
from unittest.mock import call

from sqlalchemy import and_
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.usuario import Usuario
from app.repositories import usuario_repository as repo
from app.schemas.usuario import UsuarioResponse
from tests.unit.datos import USUARIO_RESPUESTA


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = Usuario(id_usuario=7, password_hash="hash-ficticio") if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    db.get.assert_called_once_with(Usuario, 7)
    if encontrado:
        assert entidad.password_hash == "hash-ficticio"
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = Usuario()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, Usuario())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("funcion,campo,valor", [
    (repo.buscar_por_nombre_usuario, Usuario.nombre_usuario, "usuario-ficticio"),
    (repo.buscar_por_correo, Usuario.correo, "usuario@example.com"),
])
@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_nombre_de_login_o_correo(db, funcion, campo, valor, encontrado):
    entidad = Usuario(id_usuario=1) if encontrado else None
    db.scalar.return_value = entidad
    assert funcion(db, valor) is entidad
    assert db.scalar.call_args.args[0].whereclause.compare(campo == valor)
    sql = str(db.scalar.call_args.args[0].compile(dialect=mysql.dialect()))
    assert "usuario.password_hash" in sql


@pytest.mark.parametrize("filtros", [{}, {"id_rol": 2, "activo": False}, {"activo": True}])
def test_listar_y_contar_con_mismos_filtros(db, filtros):
    condiciones = []
    if "id_rol" in filtros:
        condiciones.append(Usuario.id_rol == filtros["id_rol"])
    if "activo" in filtros:
        condiciones.append(Usuario.activo == filtros["activo"])
    db.scalars.return_value.all.return_value = []
    db.scalar.return_value = 0
    assert repo.listar(db, offset=20, limit=5, **filtros) == []
    listado = db.scalars.call_args.args[0]
    if condiciones:
        assert listado.whereclause.compare(and_(*condiciones))
    else:
        assert listado.whereclause is None
    assert listado._offset_clause.value == 20
    assert listado._limit_clause.value == 5
    assert [str(c) for c in listado._order_by_clauses] == ["usuario.id_usuario"]
    assert repo.contar(db, **filtros) == 0
    conteo = db.scalar.call_args.args[0]
    if condiciones:
        assert conteo.whereclause.compare(listado.whereclause)
    else:
        assert conteo.whereclause is None
    assert conteo._limit_clause is None and conteo._offset_clause is None
    assert str(conteo.selected_columns[0]) == "count(*)"


def test_listado_con_resultados_y_conteo(db):
    entidades = [Usuario(id_usuario=3)]
    db.scalars.return_value.all.return_value = entidades
    db.scalar.return_value = 12
    assert repo.listar(db) is entidades
    assert repo.contar(db) == 12


def test_persistir_usuario_modificado_por_service(db):
    usuario = Usuario(id_usuario=1, activo=1)
    usuario.nombres = "Nombre corregido"
    usuario.id_rol = 2
    usuario.activo = 0
    usuario.password_hash = "hash-ficticio"
    usuario.ultimo_acceso = datetime(2026, 1, 1, 10)
    assert repo.actualizar(db, usuario) is usuario
    assert db.mock_calls == [call.flush()]
    assert usuario.password_hash == "hash-ficticio" and usuario.activo == 0


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, Usuario())


def test_listado_no_selecciona_hash_y_cubre_usuario_response(db):
    usuario = Usuario(**USUARIO_RESPUESTA)
    db.scalars.return_value.all.return_value = [usuario]

    resultado = repo.listar(db)
    consulta = db.scalars.call_args.args[0]
    sql = str(consulta.compile(dialect=mysql.dialect()))

    assert "usuario.password_hash" not in sql
    for campo in UsuarioResponse.model_fields:
        assert "usuario." + campo in sql
    assert UsuarioResponse.model_validate(resultado[0]).model_dump() == USUARIO_RESPUESTA
    db.get.assert_not_called()
    db.scalar.assert_not_called()
    db.flush.assert_not_called()
