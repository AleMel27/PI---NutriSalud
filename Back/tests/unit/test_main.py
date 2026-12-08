"""API de infraestructura sin endpoints ficticios ni MySQL real."""
import importlib
import json
import logging
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from fastapi.responses import PlainTextResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError
from app.utils.respuestas import respuesta_exitosa

from app.core import config


@pytest.fixture
def api(monkeypatch):
    for name in config.Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    settings = config.Settings(_env_file=None, DB_USER="usuario-ficticio", DB_PASSWORD="clave-ficticia",
                               APP_NAME="NutriSalud Prueba", APP_VERSION="0.2.0", APP_ENV="development")
    # Importar main con settings ficticios: nunca leer credenciales del usuario.
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    main = importlib.import_module("app.main")
    monkeypatch.setattr(main, "check_database_connection", lambda: True)
    dispose = MagicMock()
    monkeypatch.setattr(main, "dispose_engine", dispose)
    monkeypatch.setattr(main, "settings", settings)
    # main puede haberse importado durante la colección de pruebas de routers.
    monkeypatch.setattr(main.api, "title", settings.APP_NAME)
    monkeypatch.setattr(main.api, "version", settings.APP_VERSION)
    monkeypatch.setattr(main.api, "openapi_schema", None)
    application = main.app
    with TestClient(application, raise_server_exceptions=False) as client:
        yield main, main.api, client, dispose
    dispose.assert_called_once()


def test_raiz_nombre_version_y_sin_secretos(api):
    _, _, client, _ = api
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "success": True, "message": "NutriSalud Prueba disponible",
        "data": {"nombre": "NutriSalud Prueba", "version": "0.2.0", "entorno": "development", "estado": "activo"},
    }
    for value in ["usuario-ficticio", "clave-ficticia", "mysql", "DB_PASSWORD", "JWT_SECRET_KEY"]:
        assert value not in response.text


@pytest.mark.parametrize("connected,status,state,db", [(True, 200, "ok", "conectada"), (False, 503, "degradado", "desconectada")])
def test_health_y_raiz_independiente(api, monkeypatch, connected, status, state, db):
    main, _, client, _ = api
    monkeypatch.setattr(main, "check_database_connection", lambda: connected)
    response = client.get("/api/v1/health")
    assert response.status_code == status
    if connected:
        assert response.json() == {"success": True, "message": "El sistema se encuentra disponible",
                                   "data": {"estado": state, "api": "disponible", "base_de_datos": db}}
    else:
        assert response.json() == {"success": False, "message": "La base de datos no se encuentra disponible",
                                   "code": "BD_NO_DISPONIBLE"}
    assert client.get("/").status_code == 200


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_documentacion(api, path):
    assert api[2].get(path).status_code == 200


def test_openapi_infraestructura_y_negocio(api):
    schema = api[2].get("/openapi.json").json()
    assert {"/", "/api/v1/health"} <= set(schema["paths"])
    assert len(schema["paths"]) == 49
    assert sum(metodo in {"get", "post", "patch", "put", "delete"}
               for ruta in schema["paths"].values() for metodo in ruta) == 57
    assert schema["info"]["title"] == "NutriSalud Prueba"
    assert schema["info"]["version"] == "0.2.0"
    assert api[1].debug is False


@pytest.mark.parametrize("origin,status,allowed", [("http://localhost:4200", 200, True), ("https://no-autorizado.example", 400, False)])
def test_cors_preflight(api, origin, status, allowed):
    response = api[2].options("/api/v1/health", headers={
        "Origin": origin, "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "Authorization,Content-Type",
    })
    assert response.status_code == status
    assert response.headers.get("access-control-allow-origin") == (origin if allowed else None)


def test_cors_respuesta_simple(api):
    response = api[2].get("/", headers={"Origin": "http://localhost:4200"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:4200"
    assert response.headers["access-control-allow-credentials"] == "true"


@pytest.mark.anyio
async def test_error_validacion_saneado_sin_endpoint_ficticio(api):
    main, application, _, _ = api
    handler = application.exception_handlers[RequestValidationError]
    assert handler is main.validation_error_handler
    error = RequestValidationError([
        {"loc": ("body", "password"), "type": "value_error", "msg": "clave-ficticia", "input": "clave-ficticia", "ctx": {"error": "clave-ficticia"}},
        {"loc": ("body", "codigo"), "type": "int_parsing", "input": "123456"},
        {"loc": ("body", "clave-ficticia"), "type": "extra_forbidden", "input": "clave-ficticia"},
    ], body={"password": "clave-ficticia"})
    response = await handler(Request({"type": "http"}), error)
    assert response.status_code == 422
    body = response.body.decode()
    for secret in ["clave-ficticia", "123456", '"input"', '"ctx"']:
        assert secret not in body
    assert json.loads(body) == {"success": False, "message": "Los datos de la solicitud no son válidos", "code": "ERROR_VALIDACION"}


@pytest.mark.anyio
async def test_loc_arbitrario_no_filtra_claves_del_cliente(api):
    handler = api[1].exception_handlers[RequestValidationError]
    error = RequestValidationError([
        {"loc": ("body", "clave-ficticia", "token-ficticio"), "type": "int_parsing"},
        {"loc": ("dato-ficticio",), "type": "value_error"},
        {"loc": (), "type": "json_invalid"},
    ])
    response = await handler(Request({"type": "http"}), error)
    assert b"ficticio" not in response.body
    error = RequestValidationError([
        {"loc": ("query", "limite"), "type": "int_parsing"},
        {"loc": ("body", 123456), "type": "value_error"},
    ])
    response = await handler(Request({"type": "http"}), error)
    assert b'"limite"' not in response.body
    assert json.loads(response.body) == {"success": False, "message": "Los datos de la solicitud no son válidos", "code": "ERROR_VALIDACION"}
    assert b"123456" not in response.body


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def error_app(api):
    application = FastAPI(debug=False)
    for exception_type, handler in api[1].exception_handlers.items():
        application.add_exception_handler(exception_type, handler)
    return application


@pytest.mark.parametrize("status,code,message", [
    (400, "SOLICITUD_INVALIDA", "La solicitud no es válida"),
    (401, "NO_AUTENTICADO", "Se requiere autenticación"),
    (403, "ACCESO_DENEGADO", "No tiene permisos para realizar esta operación"),
    (404, "RECURSO_NO_ENCONTRADO", "El recurso solicitado no fue encontrado"),
    (405, "METODO_NO_PERMITIDO", "El método HTTP no está permitido"),
    (409, "CONFLICTO", "La operación genera un conflicto"),
    (422, "ERROR_VALIDACION", "Los datos de la solicitud no son válidos"),
    (429, "LIMITE_SOLICITUDES", "Demasiadas solicitudes. Inténtelo más tarde"),
    (500, "ERROR_INTERNO", "Ocurrió un error interno. Inténtelo más tarde"),
    (503, "SERVICIO_NO_DISPONIBLE", "El servicio no se encuentra disponible temporalmente"),
])
def test_http_exception_generica_sin_detail_sensible(error_app, status, code, message):
    @error_app.get("/fallo")
    def fallo():
        raise HTTPException(status, detail={"password": "clave-ficticia", "token": "token-ficticio"})

    with TestClient(error_app, raise_server_exceptions=False) as client:
        response = client.get("/fallo")
    assert response.status_code == status
    assert response.json() == {"success": False, "message": message, "code": code}
    assert "fictici" not in response.text


def test_app_error_usa_mensaje_y_codigo_de_backend(error_app):
    @error_app.get("/fallo")
    def fallo():
        raise AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")

    with TestClient(error_app) as client:
        response = client.get("/fallo")
    assert response.status_code == 404
    assert response.json() == {"success": False, "message": "El trabajador no fue encontrado",
                               "code": "TRABAJADOR_NO_ENCONTRADO"}


@pytest.mark.parametrize("status,headers", [
    (401, {"WWW-Authenticate": "Bearer"}),
    (405, {"Allow": "GET"}),
    (429, {"Retry-After": "60"}),
    (503, {"Retry-After": "120"}),
])
def test_http_exception_conserva_encabezados(error_app, status, headers):
    @error_app.get("/fallo")
    def fallo():
        raise StarletteHTTPException(status, detail="token-ficticio", headers=headers)

    with TestClient(error_app) as client:
        response = client.get("/fallo")
    assert response.status_code == status
    for name, value in headers.items():
        assert response.headers[name] == value
    assert "token-ficticio" not in response.text


@pytest.mark.parametrize("status", [418, 502])
def test_http_no_catalogado_conserva_estado_y_es_seguro(error_app, status):
    @error_app.get("/fallo")
    def fallo():
        raise HTTPException(status, detail="clave-ficticia")

    with TestClient(error_app) as client:
        response = client.get("/fallo")
    assert response.status_code == status
    assert response.json() == {"success": False, "message": "La solicitud no pudo procesarse", "code": "ERROR_HTTP"}


@pytest.mark.parametrize("status", [204, 205, 304])
def test_http_sin_cuerpo(error_app, status):
    @error_app.get("/vacio")
    def vacio():
        raise HTTPException(status, detail="clave-ficticia", headers={"X-Prueba": "conservado"})

    with TestClient(error_app) as client:
        response = client.get("/vacio")
    assert response.status_code == status
    assert response.content == b""
    assert "content-type" not in response.headers
    assert response.headers["X-Prueba"] == "conservado"


def test_204_satisfactorio_y_no_json_sin_envolver(error_app):
    @error_app.delete("/recurso", status_code=204)
    def vacio():
        return Response(status_code=204)

    @error_app.get("/archivo")
    def archivo():
        return PlainTextResponse("Contenido de prueba", headers={"Content-Disposition": 'attachment; filename="reporte.txt"'})

    with TestClient(error_app) as client:
        empty = client.delete("/recurso")
        file = client.get("/archivo")
    assert empty.status_code == 204
    assert empty.content == b""
    assert file.status_code == 200
    assert file.text == "Contenido de prueba"
    assert file.headers["content-disposition"] == 'attachment; filename="reporte.txt"'
    assert file.headers["content-type"].startswith("text/plain")


@pytest.mark.parametrize("method,path,status,code", [
    ("GET", "/no-existe", 404, "RECURSO_NO_ENCONTRADO"),
    ("POST", "/", 405, "METODO_NO_PERMITIDO"),
])
def test_errores_nativos_en_aplicacion_real(api, method, path, status, code):
    response = api[2].request(method, path)
    assert response.status_code == status
    assert response.json()["success"] is False
    assert response.json()["code"] == code
    if status == 405:
        assert "GET" in response.headers["Allow"]


def test_500_no_filtra_respuesta_ni_logs(error_app, caplog):
    secrets = ["clave-ficticia", "$2b$hash-ficticio", "token-ficticio", "123456",
               "mysql+pymysql://user:pass@host/db", "SELECT dato_medico FROM paciente",
               "contexto-interno", "Traceback"]
    @error_app.get("/fallo")
    def fallo():
        raise RuntimeError(" ".join(secrets))

    with caplog.at_level(logging.ERROR, logger="uvicorn.error"):
        with TestClient(error_app, raise_server_exceptions=False) as client:
            response = client.get("/fallo")
    assert response.status_code == 500
    assert response.json() == {"success": False, "message": "Ocurrió un error interno. Inténtelo más tarde",
                               "code": "ERROR_INTERNO"}
    assert "RuntimeError" in caplog.text
    for secret in secrets:
        assert secret not in response.text
        assert secret not in caplog.text
    assert all(record.exc_info is None for record in caplog.records)


def test_uvicorn_no_vuelve_a_registrar_trazas_sensibles(api, caplog):
    with caplog.at_level(logging.ERROR, logger="uvicorn.error"):
        try:
            raise ValueError("password-ficticio SQL token-ficticio")
        except ValueError:
            api[0].logger.error("Exception in ASGI application", exc_info=True)
    assert "password-ficticio" not in caplog.text
    assert "token-ficticio" not in caplog.text
    assert "Traceback" not in caplog.text


def test_serializacion_nativa_de_contrato_publico_y_http_201(error_app):
    from app.schemas.usuario import UsuarioResponse
    from tests.unit.datos import USUARIO_RESPUESTA
    public = UsuarioResponse.model_validate(dict(USUARIO_RESPUESTA, password_hash="hash-ficticio"))
    @error_app.post("/publico", status_code=201)
    def publico():
        return respuesta_exitosa("Usuario registrado correctamente", public)

    with TestClient(error_app) as client:
        response = client.post("/publico")
    assert response.status_code == 201
    assert response.json()["success"] is True
    assert response.json()["data"]["id_usuario"] == 1
    assert response.json()["data"]["fecha_creacion"] == "2026-11-29T12:00:00"
    assert "password_hash" not in response.text
    assert "hash-ficticio" not in response.text


def test_validacion_real_del_framework_sin_filtrar_cuerpo(error_app):
    from app.schemas.auth import LoginRequest
    @error_app.post("/validar")
    def validar(data: LoginRequest):
        return respuesta_exitosa("Solicitud válida")

    with TestClient(error_app) as client:
        response = client.post("/validar", json={"nombre_usuario": "usuario-prueba", "password": "abc",
                                                "token-ficticio": "dato-medico-ficticio"})
    assert response.status_code == 422
    assert response.json() == {"success": False, "message": "Los datos de la solicitud no son válidos",
                               "code": "ERROR_VALIDACION"}
    for value in ("abc", "usuario-prueba", "token-ficticio", "dato-medico-ficticio", "input", "ctx"):
        assert value not in response.text


def test_lista_vacia_devuelve_200(error_app):
    @error_app.get("/listado")
    def listado():
        return respuesta_exitosa("Consulta realizada correctamente", [])

    with TestClient(error_app) as client:
        response = client.get("/listado")
    assert response.status_code == 200
    assert response.json() == {"success": True, "message": "Consulta realizada correctamente", "data": []}


def test_error_500_conserva_cors_y_no_filtra_datos(api, monkeypatch):
    def fallo():
        raise RuntimeError("password-ficticio SQL token-ficticio")
    monkeypatch.setattr(api[0], "check_database_connection", fallo)
    response = api[2].get("/api/v1/health", headers={"Origin": "http://localhost:4200"})
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:4200"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert response.json() == {"success": False, "message": "Ocurrió un error interno. Inténtelo más tarde",
                               "code": "ERROR_INTERNO"}
    assert "ficticio" not in response.text
