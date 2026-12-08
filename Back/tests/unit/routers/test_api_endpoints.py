"""Pruebas de contrato HTTP aisladas: no conectan a MySQL ni envían correo."""
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_db
from app.dependencies.auth import obtener_usuario_actual
from app.main import api, app, settings
from app.models.enums import RolNombre
from app.schemas.paginacion import RespuestaPaginada
from app.services import empresa_service, reporte_service

PREFIX = settings.API_PREFIX.rstrip('/')


@pytest.fixture
def cliente_aislado(monkeypatch):
    actor = SimpleNamespace(id_usuario=7, rol=SimpleNamespace(nombre=RolNombre.ADMINISTRADOR))
    db = MagicMock()
    monkeypatch.setitem(api.dependency_overrides, get_db, lambda: db)
    cliente = TestClient(app, raise_server_exceptions=False)
    yield cliente, actor, db
    cliente.close()


def test_openapi_rutas_protegidas_y_sin_esquemas_internos():
    documento = api.openapi()
    operaciones = [(ruta, metodo, operacion) for ruta, contenido in documento['paths'].items()
                   for metodo, operacion in contenido.items() if metodo in ('get', 'post', 'patch', 'put', 'delete')]
    ids = [op['operationId'] for _, _, op in operaciones]
    assert len(ids) == len(set(ids))
    assert len(operaciones) >= 57
    for ruta, metodo, op in operaciones:
        if ruta not in ('/', PREFIX + '/health', PREFIX + '/auth/login'):
            assert op.get('security'), (metodo, ruta)
    for nombre in ('password_hash', 'codigo_hash', 'reserva_token'):
        assert nombre not in str(documento['components']['schemas'])


def test_autenticacion_obligatoria(cliente_aislado):
    cliente, _, _ = cliente_aislado
    resultado = cliente.get(PREFIX + '/empresas')
    assert resultado.status_code == 401
    assert resultado.headers['www-authenticate'] == 'Bearer'
    assert resultado.json()['success'] is False


def test_filtros_y_paginacion_en_query(cliente_aislado, monkeypatch):
    cliente, actor, db = cliente_aislado
    monkeypatch.setitem(api.dependency_overrides, obtener_usuario_actual, lambda: actor)
    listar = Mock(return_value=RespuestaPaginada(items=[], page=2, size=1, total=0, total_pages=0))
    monkeypatch.setattr(empresa_service, 'listar', listar)
    resultado = cliente.get(PREFIX + '/empresas?page=2&size=1&activo=true&busqueda=Prueba')
    assert resultado.status_code == 200
    assert resultado.json()['data']['items'] == []
    sesion, filtros, params = listar.call_args.args
    assert sesion is db and filtros.activo is True and filtros.busqueda == 'Prueba'
    assert params.page == 2 and params.size == 1


@pytest.mark.parametrize('consulta', ['page=0', 'size=0', 'desconocido=1', 'activo=texto'])
def test_filtros_invalidos_no_ejecutan_servicio(cliente_aislado, monkeypatch, consulta):
    cliente, actor, _ = cliente_aislado
    monkeypatch.setitem(api.dependency_overrides, obtener_usuario_actual, lambda: actor)
    listar = Mock()
    monkeypatch.setattr(empresa_service, 'listar', listar)
    resultado = cliente.get(PREFIX + '/empresas?' + consulta)
    assert resultado.status_code == 422
    assert resultado.json()['code'] == 'ERROR_VALIDACION'
    listar.assert_not_called()


def test_tamanio_maximo_y_ruta_invalida(cliente_aislado, monkeypatch):
    cliente, actor, _ = cliente_aislado
    monkeypatch.setitem(api.dependency_overrides, obtener_usuario_actual, lambda: actor)
    assert cliente.get(PREFIX + f'/empresas?size={get_settings().MAX_PAGE_SIZE + 1}').status_code == 422
    assert cliente.get(PREFIX + '/empresas/0').status_code == 422
    assert cliente.get(PREFIX + '/trabajadores/por-documento?tipo_documento=DNI&numero_documento=123').status_code == 422


@pytest.mark.parametrize('rol,ruta', [
    (RolNombre.ADMINISTRADOR, '/dashboard/imc'),
    (RolNombre.ADMINISTRADOR, '/evaluaciones'),
    (RolNombre.EVALUADOR, '/dashboard/general'),
    (RolNombre.EVALUADOR, '/usuarios'),
    (RolNombre.MEDICO_OCUPACIONAL, '/auditorias'),
])
def test_restricciones_por_rol(cliente_aislado, monkeypatch, rol, ruta):
    cliente, actor, _ = cliente_aislado
    actor.rol.nombre = rol
    monkeypatch.setitem(api.dependency_overrides, obtener_usuario_actual, lambda: actor)
    assert cliente.get(PREFIX + ruta).status_code == 403


def test_reporte_descargable_json(cliente_aislado, monkeypatch):
    cliente, actor, db = cliente_aislado
    monkeypatch.setitem(api.dependency_overrides, obtener_usuario_actual, lambda: actor)
    generar = Mock(return_value='{"evaluaciones":0}')
    monkeypatch.setattr(reporte_service, 'general', generar)
    resultado = cliente.get(PREFIX + '/reportes/general?periodo=dia')
    assert resultado.status_code == 200
    assert resultado.json() == {'evaluaciones': 0}
    assert resultado.headers['content-disposition'] == 'attachment; filename="nutrisalud-general.json"'
    assert resultado.headers['cache-control'] == 'no-store'
    assert generar.call_args.args[0] is db
    assert generar.call_args.kwargs['actor'] is actor
    assert generar.call_args.kwargs['periodo'] == 'dia'
