import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas import paginacion
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada


@pytest.fixture(autouse=True)
def configuracion(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="usuario_ficticio", DEFAULT_PAGE_SIZE=10, MAX_PAGE_SIZE=100)
    monkeypatch.setattr(paginacion, "get_settings", lambda: settings)
    return settings


def test_valores_predeterminados_y_maximo():
    assert PaginacionParams().model_dump() == {"page": 1, "size": 10}
    assert PaginacionParams(size=100).size == 100


@pytest.mark.parametrize("campo,valor", [
    ("page", 0), ("page", -1), ("size", 0), ("size", -1), ("size", 101),
    ("page", True), ("size", False), ("page", 1.5), ("size", 2.5),
    ("page", "1.5"), ("size", "2.0"), ("page", "abc"), ("page", None),
    ("offset", 0),
])
def test_parametros_invalidos(campo, valor):
    with pytest.raises(ValidationError):
        PaginacionParams(**{campo: valor})


def test_enteros_http():
    assert PaginacionParams(page="2", size="25").model_dump() == {"page": 2, "size": 25}


def test_limites_configurables(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", DEFAULT_PAGE_SIZE=7, MAX_PAGE_SIZE=20)
    monkeypatch.setattr(paginacion, "get_settings", lambda: settings)
    assert PaginacionParams().size == 7
    assert PaginacionParams(size="20").size == 20
    with pytest.raises(ValidationError):
        PaginacionParams(size=21)


@pytest.mark.parametrize("datos", [
    {"items": [], "page": 1, "size": 10, "total": 0, "total_pages": 0},
    {"items": [1], "page": 1, "size": 10, "total": 1, "total_pages": 1},
    {"items": [], "page": 9, "size": 10, "total": 11, "total_pages": 2},
])
def test_respuesta_paginada(datos):
    assert RespuestaPaginada[int](**datos).model_dump() == datos


@pytest.mark.parametrize("campo,valor", [("total", -1), ("total_pages", -1), ("page", 0), ("size", 0)])
def test_metadatos_invalidos(campo, valor):
    datos = dict(items=[], page=1, size=10, total=0, total_pages=0)
    datos[campo] = valor
    with pytest.raises(ValidationError):
        RespuestaPaginada[int](**datos)


def test_query_parameters_con_fastapi():
    from typing import Annotated
    from fastapi import FastAPI, Query
    from fastapi.testclient import TestClient

    app = FastAPI()

    @app.get("/")
    def consultar(params: Annotated[PaginacionParams, Query()]):
        return params

    with TestClient(app) as client:
        assert client.get("/").json() == {"page": 1, "size": 10}
        assert client.get("/?page=2&size=25").json() == {"page": 2, "size": 25}
        assert client.get("/?page=1.5").status_code == 422
        assert client.get("/?offset=0").status_code == 422
