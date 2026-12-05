from typing import Annotated
from unittest.mock import Mock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.exceptions import AppError
from app.dependencies import auth
from app.dependencies.roles import requerir_roles
from tests.soporte_rbac import manejadores_rbac
from app.models.rol import Rol
from app.models.usuario import Usuario


@pytest.fixture
def cliente(monkeypatch, manejadores_rbac):
    db = Mock()
    usuario = Usuario(id_usuario=7, id_rol=3, activo=True, rol=Rol(id_rol=3, nombre="MEDICO_OCUPACIONAL"))
    buscar = Mock(return_value=usuario)
    decodificar = Mock(return_value={"sub": "7", "rol": "ADMINISTRADOR"})
    monkeypatch.setattr(auth.usuario_repository, "buscar_para_autenticacion", buscar)
    monkeypatch.setattr(auth, "decode_access_token", decodificar)
    app = FastAPI()
    app.add_exception_handler(AppError, manejadores_rbac.app_error_handler)
    app.add_exception_handler(Exception, manejadores_rbac.unexpected_error_handler)
    app.dependency_overrides[get_db] = lambda: db

    @app.get("/usuario")
    def identidad(actual: Annotated[Usuario, Depends(auth.obtener_usuario_actual)]):
        return {"id": actual.id_usuario, "rol": actual.rol.nombre}

    @app.get("/admin")
    def admin(actual: Annotated[Usuario, Depends(requerir_roles("ADMINISTRADOR"))]):
        return {"id": actual.id_usuario}

    @app.get("/medicion")
    def medicion(actual: Annotated[Usuario, Depends(requerir_roles("MEDICO_OCUPACIONAL", "EVALUADOR"))]):
        return {"id": actual.id_usuario}

    @app.get("/sin-permisos")
    def denegado(actual: Annotated[Usuario, Depends(requerir_roles())]):
        return {"id": actual.id_usuario}

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, db, usuario, buscar, decodificar
    db.close.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize("cabecera,codigo", [(None, "NO_AUTENTICADO"), ("", "NO_AUTENTICADO"), ("Basic secreto-ficticio", "TOKEN_INVALIDO"), ("Bearer", "TOKEN_INVALIDO"), ("texto-malformado", "TOKEN_INVALIDO")])
def test_credenciales_ausentes_o_malformadas(cliente, cabecera, codigo):
    client, db, usuario, buscar, decodificar = cliente
    response = client.get("/usuario", headers={} if cabecera is None else {"Authorization": cabecera})
    assert response.status_code == 401 and response.json()["code"] == codigo
    assert response.json()["success"] is False
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert "secreto-ficticio" not in response.text
    decodificar.assert_not_called()
    buscar.assert_not_called()


@pytest.mark.parametrize("caso", ["invalido", "expirado", "inexistente", "inactivo"])
def test_token_o_cuenta_invalidos(cliente, caso):
    client, db, usuario, buscar, decodificar = cliente
    if caso in {"invalido", "expirado"}:
        decodificar.return_value = None
    elif caso == "inexistente":
        buscar.return_value = None
    else:
        usuario.activo = False
    response = client.get("/usuario", headers={"Authorization": "Bearer token-ficticio"})
    assert response.status_code == 401
    assert response.json() == {"success": False, "message": "La sesión no es válida o ha expirado", "code": "TOKEN_INVALIDO"}
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert "token-ficticio" not in response.text


def test_usuario_activo_y_rol_actual_sin_confiar_en_claim_rol(cliente):
    client, db, usuario, buscar, decodificar = cliente
    response = client.get("/usuario", headers={"Authorization": "Bearer token-ficticio"})
    assert response.json() == {"id": 7, "rol": "MEDICO_OCUPACIONAL"}
    buscar.assert_called_once_with(db, 7)
    assert client.get("/admin", headers={"Authorization": "Bearer token-ficticio"}).status_code == 403
    assert client.get("/medicion", headers={"Authorization": "Bearer token-ficticio"}).status_code == 200
    usuario.rol = Rol(id_rol=8, nombre="ADMINISTRADOR")
    assert client.get("/admin", headers={"Authorization": "Bearer token-ficticio"}).status_code == 200
    assert client.get("/medicion", headers={"Authorization": "Bearer token-ficticio"}).status_code == 403
    assert client.get("/sin-permisos", headers={"Authorization": "Bearer token-ficticio"}).status_code == 403


def test_configuracion_jwt_invalida_es_error_interno(cliente):
    client, db, usuario, buscar, decodificar = cliente
    decodificar.side_effect = ValueError("secreto-servidor-ficticio")
    response = client.get("/usuario", headers={"Authorization": "Bearer token-ficticio"})
    assert response.status_code == 500 and response.json()["code"] == "ERROR_INTERNO"
    assert "secreto-servidor-ficticio" not in response.text
    assert "WWW-Authenticate" not in response.headers
    buscar.assert_not_called()


@pytest.mark.parametrize("nombre,medico,multiple", [("MEDICO_OCUPACIONAL", True, True), ("EVALUADOR", False, True), ("ADMINISTRADOR", False, False)])
def test_combinaciones_generales_no_dan_superpermiso_al_administrador(nombre, medico, multiple):
    usuario = Usuario(id_usuario=7, activo=True, rol=Rol(id_rol=8, nombre=nombre))
    for permitidos, esperado in [(('MEDICO_OCUPACIONAL',), medico), (('MEDICO_OCUPACIONAL', 'EVALUADOR'), multiple)]:
        verificar = requerir_roles(*permitidos)
        if esperado:
            assert verificar(usuario) is usuario
        else:
            with pytest.raises(AppError) as error:
                verificar(usuario)
            assert (error.value.status_code, error.value.code) == (403, "ACCESO_DENEGADO")



@pytest.mark.parametrize("rol", ["OTRO", 1])
def test_configuracion_de_roles_solo_admite_nombres_oficiales(rol):
    with pytest.raises(ValueError):
        requerir_roles(rol)
