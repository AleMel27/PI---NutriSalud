from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.core.exceptions import AppError
from app.schemas.auth import CambioPasswordRequest, LoginRequest
from app.services import auth_service as servicio


@pytest.fixture
def dependencias(monkeypatch, usuario):
    funciones = {
        "buscar": Mock(return_value=usuario), "actualizar": Mock(), "auditar": Mock(),
        "verificar": Mock(return_value=True), "hash": Mock(return_value="nuevo-hash-ficticio"),
        "token": Mock(return_value="token-ficticio"),
    }
    monkeypatch.setattr(servicio.usuario_repository, "buscar_por_nombre_usuario", funciones["buscar"])
    monkeypatch.setattr(servicio.usuario_repository, "actualizar", funciones["actualizar"])
    monkeypatch.setattr(servicio.auditoria_service, "registrar", funciones["auditar"])
    monkeypatch.setattr(servicio.security, "verify_password", funciones["verificar"])
    monkeypatch.setattr(servicio.security, "hash_password", funciones["hash"])
    monkeypatch.setattr(servicio.security, "create_access_token", funciones["token"])
    return funciones


def test_login_correcto_fecha_token_auditoria_y_commit(db, usuario, dependencias, monkeypatch):
    fecha = datetime(2026, 11, 29, 13, 2, 1, 500, tzinfo=timezone(timedelta(hours=-5)))
    monkeypatch.setattr(servicio, "ahora_peru", lambda: fecha)
    datos = LoginRequest(nombre_usuario="mramirez", password="abcdef")
    salida = servicio.iniciar_sesion(db, datos)
    assert salida.access_token == "token-ficticio" and salida.token_type == "bearer"
    assert salida.usuario.ultimo_acceso == datetime(2026, 11, 29, 13, 2, 1)
    dependencias["verificar"].assert_called_once_with(datos.password, usuario.password_hash)
    dependencias["token"].assert_called_once_with(usuario.id_usuario)
    db.refresh.assert_called_once_with(usuario, with_for_update=True)
    db.commit.assert_called_once()
    db.rollback.assert_not_called()
    auditoria = dependencias["auditar"].call_args.args[1]
    assert auditoria.accion == "INICIAR_SESION" and auditoria.detalle is None
    assert "password" not in salida.model_dump_json()
    assert "hash-ficticio" not in salida.model_dump_json()


@pytest.mark.parametrize("caso", ["inexistente", "inactivo", "password_incorrecta"])
def test_credenciales_invalidas_mismo_error_y_verificacion(db, usuario, dependencias, caso):
    if caso == "inexistente":
        dependencias["buscar"].return_value = None
    elif caso == "inactivo":
        usuario.activo = False
    else:
        dependencias["verificar"].return_value = False
    with pytest.raises(AppError) as error:
        servicio.iniciar_sesion(db, LoginRequest(nombre_usuario="mramirez", password="abcdef"))
    assert (error.value.status_code, error.value.code, error.value.message) == (401, "CREDENCIALES_INVALIDAS", "Usuario o contraseña incorrectos")
    dependencias["verificar"].assert_called_once()
    if caso == "inexistente":
        assert dependencias["verificar"].call_args.args[1] == servicio._HASH_FICTICIO
        db.refresh.assert_not_called()
    dependencias["token"].assert_not_called()
    dependencias["hash"].assert_not_called()
    dependencias["auditar"].assert_not_called()
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_cambio_password(db, usuario, dependencias):
    datos = CambioPasswordRequest(password_actual="abcdef", password_nuevo="ghijkl")
    assert servicio.cambiar_password(db, usuario, datos) is None
    assert usuario.password_hash == "nuevo-hash-ficticio"
    dependencias["hash"].assert_called_once_with(datos.password_nuevo)
    evento = dependencias["auditar"].call_args.args[1]
    assert evento.accion == "CAMBIAR_PASSWORD" and evento.detalle is None
    db.commit.assert_called_once()
    db.rollback.assert_not_called()


@pytest.mark.parametrize("caso,codigo,http", [("inactivo", "NO_AUTENTICADO", 401), ("incorrecta", "PASSWORD_ACTUAL_INCORRECTA", 400), ("igual", "PASSWORD_IGUAL", 400)])
def test_cambio_rechazado(db, usuario, dependencias, caso, codigo, http):
    if caso == "inactivo":
        usuario.activo = False
    elif caso == "incorrecta":
        dependencias["verificar"].return_value = False
    nuevo = "abcdef" if caso == "igual" else "ghijkl"
    with pytest.raises(AppError) as error:
        servicio.cambiar_password(db, usuario, CambioPasswordRequest(password_actual="abcdef", password_nuevo=nuevo))
    assert (error.value.status_code, error.value.code) == (http, codigo)
    dependencias["hash"].assert_not_called()
    dependencias["auditar"].assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize("operacion", ["login", "password"])
@pytest.mark.parametrize("fallo", ["persistencia", "auditoria", "commit"])
def test_error_hace_rollback_y_no_devuelve_resultado(db, usuario, dependencias, operacion, fallo):
    if fallo == "persistencia":
        dependencias["actualizar"].side_effect = RuntimeError("fallo sintético")
    elif fallo == "auditoria":
        dependencias["auditar"].side_effect = RuntimeError("fallo sintético")
    else:
        db.commit.side_effect = RuntimeError("fallo sintético")
    with pytest.raises(RuntimeError):
        if operacion == "login":
            servicio.iniciar_sesion(db, LoginRequest(nombre_usuario="mramirez", password="abcdef"))
        else:
            servicio.cambiar_password(db, usuario, CambioPasswordRequest(password_actual="abcdef", password_nuevo="ghijkl"))
    db.rollback.assert_called_once()
    db.close.assert_not_called()
