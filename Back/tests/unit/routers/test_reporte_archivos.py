from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient
from app.core.database import get_db
from app.dependencies.auth import obtener_usuario_actual
from app.main import api, app, settings
from app.models.enums import RolNombre
from app.services import reporte_service, dashboard_service

PREFIX = settings.API_PREFIX.rstrip('/')


@pytest.fixture
def cliente(monkeypatch):
    actor = SimpleNamespace(id_usuario=7, rol=SimpleNamespace(nombre=RolNombre.ADMINISTRADOR))
    db = MagicMock()
    monkeypatch.setitem(api.dependency_overrides, get_db, lambda: db)
    monkeypatch.setitem(api.dependency_overrides, obtener_usuario_actual, lambda: actor)
    with_cliente = TestClient(app, raise_server_exceptions=False)
    yield with_cliente, actor, db
    with_cliente.close()


@pytest.mark.parametrize('formato,magic', [('pdf', b'%PDF-'), ('xlsx', b'PK')])
def test_general_descarga(cliente, monkeypatch, formato, magic):
    http, actor, db = cliente
    generar = Mock(return_value='{"evaluaciones":0}')
    monkeypatch.setattr(reporte_service, 'general', generar)
    r = http.get(f'{PREFIX}/reportes/general/{formato}?periodo=dia')
    assert r.status_code == 200 and r.content.startswith(magic)
    assert r.headers['cache-control'] == 'no-store'
    assert r.headers['content-disposition'] == f'attachment; filename="nutrisalud-general.{formato}"'
    assert generar.call_args.kwargs['actor'] is actor
    assert generar.call_args.kwargs['periodo'] == 'dia'


@pytest.mark.parametrize('ruta', ['imc/pdf', 'salto-vertical/xlsx', 'trabajadores/1/seguimiento/pdf'])
def test_admin_no_exporta_clinica(cliente, ruta):
    http, _, _ = cliente
    assert http.get(f'{PREFIX}/reportes/{ruta}').status_code == 403


def test_evaluador_no_exporta_general(cliente):
    http, actor, _ = cliente
    actor.rol.nombre = RolNombre.EVALUADOR
    assert http.get(f'{PREFIX}/reportes/general/pdf').status_code == 403


def test_medico_seguimiento(cliente, monkeypatch):
    http, actor, db = cliente
    actor.rol.nombre = RolNombre.MEDICO_OCUPACIONAL
    generar = Mock(return_value=SimpleNamespace(model_dump_json=lambda: '{"id_trabajador":1,"serie_imc":[]}'))
    monkeypatch.setattr(dashboard_service, 'seguimiento', generar)
    r = http.get(f'{PREFIX}/reportes/trabajadores/1/seguimiento/xlsx')
    assert r.status_code == 200 and r.content.startswith(b'PK')
    assert generar.call_args.args[1] == 1
    assert generar.call_args.kwargs['actor'] is actor


def test_formato_invalido(cliente):
    http, _, _ = cliente
    assert http.get(f'{PREFIX}/reportes/general/csv').status_code == 422
