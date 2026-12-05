from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from fastapi.exceptions import RequestValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, object_session

from app.core import security
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.dependencies.auth import obtener_usuario_actual
from app.dependencies.roles import requerir_roles
from tests.soporte_rbac import manejadores_rbac
from app.models.auditoria import Auditoria
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.repositories import rol_repository, usuario_repository
from app.schemas.auth import CambioPasswordRequest, LoginRequest
from app.schemas.usuario import UsuarioUpdate
from app.services import auth_service, usuario_service
from app.utils.respuestas import respuesta_exitosa
from tests.integration.rbac_datos import crear_cuenta, limpiar_cuentas, roles_rbac


@pytest.fixture(autouse=True)
def jwt_ficticio(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", JWT_SECRET_KEY="clave-rbac-ficticia-de-al-menos-32-bytes")
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    return settings


@pytest.fixture
def cliente_rbac(motor_pruebas, manejadores_rbac):
    app = FastAPI()
    app.add_exception_handler(AppError, manejadores_rbac.app_error_handler)
    app.add_exception_handler(Exception, manejadores_rbac.unexpected_error_handler)
    app.add_exception_handler(RequestValidationError, manejadores_rbac.validation_error_handler)

    def sesion():
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as db:
            try:
                yield db
            finally:
                db.rollback()

    app.dependency_overrides[get_db] = sesion

    @app.get("/perfil")
    def perfil(usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
        return {"id": usuario.id_usuario, "rol": usuario.rol.nombre, "misma_sesion": object_session(usuario) is db}

    @app.get("/admin")
    def admin(usuario: Usuario = Depends(requerir_roles(RolNombre.ADMINISTRADOR)),
              mismo: Usuario = Depends(obtener_usuario_actual)):
        assert usuario is mismo
        return {"id": usuario.id_usuario}

    @app.patch("/usuarios/{identificador}")
    def actualizar(identificador: int, datos: UsuarioUpdate,
                   actor: Usuario = Depends(requerir_roles(RolNombre.ADMINISTRADOR)), db: Session = Depends(get_db)):
        return respuesta_exitosa("Usuario actualizado correctamente", usuario_service.actualizar(db, identificador, datos, actor=actor))

    @app.post("/password")
    def password(datos: CambioPasswordRequest, usuario: Usuario = Depends(obtener_usuario_actual), db: Session = Depends(get_db)):
        auth_service.cambiar_password(db, usuario, datos)
        return respuesta_exitosa("Contraseña actualizada correctamente")

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def cuenta_rbac(db, roles_rbac, motor_pruebas):
    cuenta = crear_cuenta(db, roles_rbac[RolNombre.MEDICO_OCUPACIONAL], "token")
    identificador = cuenta.id_usuario
    db.commit()
    yield identificador
    db.rollback()
    limpiar_cuentas(motor_pruebas, [identificador])


def test_autenticacion_una_consulta_rol_actual_y_hash_diferido(db, cuenta_rbac, roles_rbac, cliente_rbac, consultas, motor_pruebas):
    token = security.create_access_token(cuenta_rbac)
    id_admin = roles_rbac[RolNombre.ADMINISTRADOR].id_rol
    db.rollback()
    consultas.clear()
    cabecera = {"Authorization": f"Bearer {token}"}
    response = cliente_rbac.get("/perfil", headers=cabecera)
    assert response.json() == {"id": cuenta_rbac, "rol": "MEDICO_OCUPACIONAL", "misma_sesion": True}
    assert len(consultas) == 1 and "JOIN rol" in consultas[0] and "password_hash" not in consultas[0]
    assert "password" not in response.text
    consultas.clear()
    assert cliente_rbac.get("/admin", headers=cabecera).status_code == 403
    assert len(consultas) == 1
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as cambio:
        cambio.get(Usuario, cuenta_rbac).id_rol = id_admin
        cambio.commit()
    consultas.clear()
    assert cliente_rbac.get("/admin", headers=cabecera).status_code == 200
    assert len(consultas) == 1
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as cambio:
        cambio.get(Usuario, cuenta_rbac).activo = False
        cambio.commit()
    consultas.clear()
    response = cliente_rbac.get("/perfil", headers=cabecera)
    assert response.status_code == 401 and response.json()["code"] == "TOKEN_INVALIDO"
    assert response.headers["WWW-Authenticate"] == "Bearer" and len(consultas) == 1
    response = cliente_rbac.post("/password", headers=cabecera, json={"password_actual": "abcdef", "password_nuevo": "ghijkl"})
    assert response.status_code == 401 and response.json()["code"] == "TOKEN_INVALIDO"
    assert motor_pruebas.pool.checkedout() == 0


def test_jwt_expirado_real(db, cuenta_rbac, cliente_rbac, jwt_ficticio, consultas):
    ahora = datetime.now(timezone.utc)
    token = jwt.encode({"sub": str(cuenta_rbac), "iat": ahora - timedelta(minutes=2), "exp": ahora - timedelta(minutes=1),
                        "iss": jwt_ficticio.JWT_ISSUER, "aud": jwt_ficticio.JWT_AUDIENCE},
                       jwt_ficticio.JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    consultas.clear()
    response = cliente_rbac.get("/perfil", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401 and response.json()["code"] == "TOKEN_INVALIDO"
    assert len(consultas) == 0


@pytest.mark.parametrize("nombre", [RolNombre.MEDICO_OCUPACIONAL, RolNombre.EVALUADOR])
def test_service_rechaza_no_administradores(db, roles_rbac, motor_pruebas, nombre):
    actor = crear_cuenta(db, roles_rbac[nombre], "sin-permiso")
    objetivo = crear_cuenta(db, roles_rbac[nombre], "objetivo")
    ids = [actor.id_usuario, objetivo.id_usuario]
    db.commit()
    try:
        with pytest.raises(AppError) as error:
            usuario_service.actualizar(db, ids[1], UsuarioUpdate(nombres="Prohibido"), actor=actor)
        assert (error.value.status_code, error.value.code) == (403, "ACCESO_DENEGADO")
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
            assert lector.get(Usuario, ids[1]).nombres == "Cuenta sintética"
            assert lector.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.id_usuario == ids[0])) == 0
    finally:
        db.rollback()
        limpiar_cuentas(motor_pruebas, ids)


@pytest.mark.parametrize("cambios,codigo", [({"activo": False}, "AUTODESACTIVACION_NO_PERMITIDA"), ({"id_rol": "otro"}, "CAMBIO_ROL_PROPIO_NO_PERMITIDO")])
def test_endpoint_general_protege_cuenta_propia(db, roles_rbac, cliente_rbac, motor_pruebas, cambios, codigo):
    actor = crear_cuenta(db, roles_rbac[RolNombre.ADMINISTRADOR], "propio")
    identificador, id_admin = actor.id_usuario, actor.id_rol
    otro = roles_rbac[RolNombre.EVALUADOR].id_rol
    db.commit()
    try:
        if cambios.get("id_rol") == "otro":
            cambios = {"id_rol": otro}
        token = security.create_access_token(identificador)
        response = cliente_rbac.patch(f"/usuarios/{identificador}", headers={"Authorization": f"Bearer {token}"}, json=cambios)
        assert response.status_code == 403 and response.json()["code"] == codigo
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
            actual = lector.get(Usuario, identificador)
            assert actual.activo and actual.id_rol == id_admin
            assert lector.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.id_usuario == identificador)) == 0
        response = cliente_rbac.patch(f"/usuarios/{identificador}", headers={"Authorization": f"Bearer {token}"}, json={"id_rol": id_admin, "nombres": "Permitido"})
        assert response.status_code == 200 and response.json()["data"]["id_rol"] == id_admin
    finally:
        db.rollback()
        limpiar_cuentas(motor_pruebas, [identificador])


@pytest.fixture
def dos_administradores(db, roles_rbac, motor_pruebas):
    rol = roles_rbac[RolNombre.ADMINISTRADOR]
    id_rol, otro_rol = rol.id_rol, roles_rbac[RolNombre.EVALUADOR].id_rol
    db.commit()
    previos = db.scalar(select(func.count()).select_from(Usuario).where(Usuario.id_rol == id_rol, Usuario.activo == 1))
    assert previos == 0, "No puede aislarse el escenario exacto: existen administradores activos previos; no se modifican"
    cuentas = [crear_cuenta(db, rol, "admin-a"), crear_cuenta(db, rol, "admin-b")]
    ids = [cuenta.id_usuario for cuenta in cuentas]
    db.commit()
    assert db.scalar(select(func.count()).select_from(Usuario).where(Usuario.id_rol == id_rol, Usuario.activo == 1)) == 2
    db.rollback()
    yield ids, id_rol, otro_rol
    db.rollback()
    limpiar_cuentas(motor_pruebas, ids)


@pytest.mark.parametrize("acciones", [("desactivar", "desactivar"), ("rol", "rol"), ("desactivar", "rol")])
def test_administradores_cruzados_no_eliminan_ultimo(db, dos_administradores, motor_pruebas, acciones):
    ids, id_admin, id_evaluador = dos_administradores
    barrera = Barrier(2)

    def operar(indice):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = usuario_repository.buscar_para_autenticacion(session, ids[indice])
            barrera.wait(timeout=5)  # Ambos actores/snapshots se cargaron antes de competir.
            try:
                if acciones[indice] == "desactivar":
                    usuario_service.desactivar(session, ids[1-indice], actor=actor)
                else:
                    usuario_service.actualizar(session, ids[1-indice], UsuarioUpdate(id_rol=id_evaluador), actor=actor)
                return "confirmado"
            except AppError as error:
                assert (error.status_code, error.code) == (403, "ACCESO_DENEGADO")
                return "rechazado"

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(operar, indice) for indice in range(2)]
        assert sorted(futuro.result(timeout=15) for futuro in futuros) == ["confirmado", "rechazado"]
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        assert lector.scalar(select(func.count()).select_from(Usuario).where(Usuario.id_rol == id_admin, Usuario.activo == 1)) == 1
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.id_usuario.in_(ids))) == 1
    assert motor_pruebas.pool.checkedout() == 0


@pytest.mark.parametrize("operacion", ["login", "password"])
def test_interaccion_bloqueos_auth_y_administracion(db, dos_administradores, motor_pruebas, monkeypatch, operacion):
    ids, _, _ = dos_administradores
    usuario = db.get(Usuario, ids[1])
    usuario.password_hash = security.hash_password("abcdef")
    nombre = usuario.nombre_usuario
    db.commit()
    coordinado = Event()
    buscar = rol_repository.buscar_por_nombre

    def bloquear_y_avisar(session, nombre, **kwargs):
        rol = buscar(session, nombre, **kwargs)
        if kwargs.get("bloquear"):
            coordinado.set()
        return rol

    monkeypatch.setattr(rol_repository, "buscar_por_nombre", bloquear_y_avisar)

    def administrar():
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = usuario_repository.buscar_para_autenticacion(session, ids[0])
            return usuario_service.actualizar(session, ids[1], UsuarioUpdate(nombres="Administrado"), actor=actor)

    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as autenticacion:
        actual = usuario_repository.buscar_por_id(autenticacion, ids[1], bloquear=True)
        with ThreadPoolExecutor(max_workers=1) as ejecutor:
            futuro = ejecutor.submit(administrar)
            try:
                assert coordinado.wait(timeout=5)
                if operacion == "login":
                    auth_service.iniciar_sesion(autenticacion, LoginRequest(nombre_usuario=nombre, password="abcdef"))
                else:
                    auth_service.cambiar_password(autenticacion, actual, CambioPasswordRequest(password_actual="abcdef", password_nuevo="ghijkl"))
            finally:
                autenticacion.rollback()
            assert futuro.result(timeout=15).nombres == "Administrado"



def test_password_no_admite_identidad_arbitraria_en_body(db, cuenta_rbac, cliente_rbac, motor_pruebas):
    token = security.create_access_token(cuenta_rbac)
    response = cliente_rbac.post("/password", headers={"Authorization": f"Bearer {token}"}, json={
        "id_usuario": 999999, "password_actual": "abcdef", "password_nuevo": "ghijkl",
    })
    assert response.status_code == 422 and response.json()["code"] == "ERROR_VALIDACION"
    assert "abcdef" not in response.text and "ghijkl" not in response.text
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        assert lector.get(Usuario, cuenta_rbac).password_hash == "hash-ficticio"
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.id_usuario == cuenta_rbac)) == 0
