from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.usuario import Usuario
from app.schemas.auth import CambioPasswordRequest, LoginRequest
from app.schemas.usuario import UsuarioCreate
from app.services import auth_service, usuario_service

from tests.integration.rbac_datos import actor_admin, roles_rbac


@pytest.fixture(autouse=True)
def jwt_ficticio(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", JWT_SECRET_KEY="clave-ficticia-de-pruebas-con-32-bytes-minimos")
    monkeypatch.setattr(security, "get_settings", lambda: settings)


@pytest.fixture
def cuenta(db, datos, actor_admin):
    entrada = UsuarioCreate(id_rol=datos.catalogos.rol, nombres="Cuenta", apellidos="Sintética",
                            correo=f"svc-{datos.marca}@example.com", nombre_usuario=f"svc-{datos.marca}", password="abcdef")
    respuesta = usuario_service.registrar(db, entrada, actor=actor_admin)
    return respuesta


def test_registro_login_token_ultimo_acceso_y_auditoria(db, datos, cuenta, motor_pruebas):
    login = auth_service.iniciar_sesion(db, LoginRequest(nombre_usuario=cuenta.nombre_usuario, password="abcdef"))
    claims = security.decode_access_token(login.access_token)
    assert claims["sub"] == str(cuenta.id_usuario)
    assert login.usuario.id_usuario == cuenta.id_usuario
    assert login.usuario.ultimo_acceso.tzinfo is None and login.usuario.ultimo_acceso.microsecond == 0
    assert "password" not in login.model_dump_json()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        persistido = lector.get(Usuario, cuenta.id_usuario)
        assert persistido.ultimo_acceso == login.usuario.ultimo_acceso
        assert security.verify_password("abcdef", persistido.password_hash)
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.accion == "INICIAR_SESION", Auditoria.id_usuario == cuenta.id_usuario,
        )) == 1


@pytest.mark.parametrize("caso", ["ausente", "inactivo", "incorrecta"])
def test_login_rechazado_sin_auditoria(db, datos, cuenta, caso, actor_admin):
    nombre, password = cuenta.nombre_usuario, "abcdef"
    if caso == "ausente":
        nombre = f"ausente-{datos.marca}"
    elif caso == "inactivo":
        usuario_service.desactivar(db, cuenta.id_usuario, actor=actor_admin)
    else:
        password = "incorrecta"
    with pytest.raises(AppError) as error:
        auth_service.iniciar_sesion(db, LoginRequest(nombre_usuario=nombre, password=password))
    assert (error.value.status_code, error.value.code) == (401, "CREDENCIALES_INVALIDAS")
    assert db.scalar(select(func.count()).select_from(Auditoria).where(
        Auditoria.accion == "INICIAR_SESION", Auditoria.id_usuario == cuenta.id_usuario,
    )) == 0


def test_cambio_real_no_revoca_jwt_anteriores(db, cuenta, motor_pruebas):
    token = auth_service.iniciar_sesion(db, LoginRequest(nombre_usuario=cuenta.nombre_usuario, password="abcdef")).access_token
    usuario = db.get(Usuario, cuenta.id_usuario)
    assert auth_service.cambiar_password(db, usuario, CambioPasswordRequest(password_actual="abcdef", password_nuevo="ghijkl")) is None
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        persistido = lector.get(Usuario, cuenta.id_usuario)
        assert security.verify_password("ghijkl", persistido.password_hash)
        assert not security.verify_password("abcdef", persistido.password_hash)
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.accion == "CAMBIAR_PASSWORD", Auditoria.id_usuario == cuenta.id_usuario,
        )) == 1
    assert security.decode_access_token(token) is not None
    with pytest.raises(AppError):
        auth_service.iniciar_sesion(db, LoginRequest(nombre_usuario=cuenta.nombre_usuario, password="abcdef"))
    assert auth_service.iniciar_sesion(db, LoginRequest(nombre_usuario=cuenta.nombre_usuario, password="ghijkl")).usuario.id_usuario == cuenta.id_usuario


def test_cambio_password_concurrente_relee_bajo_bloqueo(db, cuenta, motor_pruebas):
    identificador = cuenta.id_usuario
    db.rollback()
    barrera = Barrier(2)

    def cambiar(nuevo):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            usuario = session.get(Usuario, identificador)
            barrera.wait(timeout=5)
            try:
                auth_service.cambiar_password(session, usuario, CambioPasswordRequest(password_actual="abcdef", password_nuevo=nuevo))
                return "confirmado"
            except AppError as error:
                assert error.code == "PASSWORD_ACTUAL_INCORRECTA"
                return "rechazado"

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(cambiar, nuevo) for nuevo in ["ghijkl", "mnopqr"]]
        assert sorted(futuro.result(timeout=15) for futuro in futuros) == ["confirmado", "rechazado"]
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.accion == "CAMBIAR_PASSWORD", Auditoria.id_usuario == identificador,
        )) == 1
