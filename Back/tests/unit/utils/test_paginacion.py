import pytest

from app.core.config import Settings
from app.schemas import paginacion
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.schemas.usuario import UsuarioResponse
from app.utils.paginacion import calcular_offset, calcular_total_pages, construir_paginacion
from tests.unit.datos import USUARIO_RESPUESTA


@pytest.fixture(autouse=True)
def configuracion(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio")
    monkeypatch.setattr(paginacion, "get_settings", lambda: settings)


@pytest.mark.parametrize("page,size,esperado", [(1, 10, 0), (2, 10, 10), (4, 25, 75)])
def test_offset(page, size, esperado):
    assert calcular_offset(PaginacionParams(page=page, size=size)) == esperado


@pytest.mark.parametrize("total,size,esperado", [(0, 10, 0), (1, 10, 1), (10, 10, 1), (11, 10, 2), (25, 10, 3)])
def test_total_pages(total, size, esperado):
    assert calcular_total_pages(total, size) == esperado


@pytest.mark.parametrize("page,total,items,paginas", [(1, 0, [], 0), (1, 1, [1], 1), (2, 11, [11], 2), (9, 11, [], 2)])
def test_construccion(page, total, items, paginas):
    salida = construir_paginacion(items, total, PaginacionParams(page=page))
    assert salida.model_dump() == dict(items=items, page=page, size=10, total=total, total_pages=paginas)
    assert set(salida.model_dump()) == {"items", "page", "size", "total", "total_pages"}


def test_utilidad_conserva_dto_publico_materializado():
    usuario = UsuarioResponse(**USUARIO_RESPUESTA)
    salida = construir_paginacion([usuario], 1, PaginacionParams())
    assert salida.items[0] is usuario
    respuesta = RespuestaPaginada[UsuarioResponse].model_validate(salida.model_dump())
    assert respuesta.items[0].id_usuario == 1
    assert "password_hash" not in respuesta.model_dump_json()
