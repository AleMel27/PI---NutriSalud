from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.filtros import AuditoriaFiltros
from app.schemas.paginacion import PaginacionParams
from app.services import auditoria_service as servicio
from tests.unit.datos import AUDITORIA_RESPUESTA


def test_registrar_no_confirma_ni_devuelve_orm(db, monkeypatch):
    guardar = Mock()
    monkeypatch.setattr(servicio.auditoria_repository, "registrar", guardar)
    datos = AuditoriaCreateInterna(id_usuario=1, accion="ACTUALIZAR", entidad="usuario", id_entidad=2, detalle={"campos": ["nombres"]})
    assert servicio.registrar(db, datos) is None
    entidad = guardar.call_args.args[1]
    assert entidad.id_usuario == 1 and entidad.detalle == {"campos": ["nombres"]}
    db.commit.assert_not_called()
    db.rollback.assert_not_called()
    db.close.assert_not_called()


@pytest.mark.parametrize("detalle", [{"password": "ficticio"}, {"token": "ficticio"}, {"datos": {"password_hash": "ficticio"}}])
def test_secretos_rechazados_por_contrato(detalle):
    with pytest.raises(ValidationError):
        AuditoriaCreateInterna(accion="PRUEBA", detalle=detalle)


def test_error_de_persistencia_se_propaga_al_service_invocante(db, monkeypatch):
    guardar = Mock(side_effect=RuntimeError("fallo sintético"))
    monkeypatch.setattr(servicio.auditoria_repository, "registrar", guardar)
    with pytest.raises(RuntimeError):
        servicio.registrar(db, AuditoriaCreateInterna(accion="PRUEBA"))
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


@pytest.mark.parametrize("existe", [True, False])
def test_buscar(db, monkeypatch, existe):
    entidad = Auditoria(**AUDITORIA_RESPUESTA)
    monkeypatch.setattr(servicio.auditoria_repository, "buscar_por_id", lambda session, identifier: entidad if existe else None)
    if existe:
        assert servicio.buscar_por_id(db, 1).id_auditoria == 1
    else:
        with pytest.raises(AppError) as error:
            servicio.buscar_por_id(db, 1)
        assert (error.value.status_code, error.value.code) == (404, "RECURSO_NO_ENCONTRADO")


@pytest.mark.parametrize("vacio", [False, True])
def test_listar_con_los_mismos_filtros_y_paginacion(db, monkeypatch, vacio):
    listar = Mock(return_value=[] if vacio else [Auditoria(**AUDITORIA_RESPUESTA)])
    contar = Mock(return_value=0 if vacio else 11)
    monkeypatch.setattr(servicio.auditoria_repository, "listar", listar)
    monkeypatch.setattr(servicio.auditoria_repository, "contar", contar)
    filtro = AuditoriaFiltros(id_usuario=1, accion="ACTUALIZAR")
    salida = servicio.listar(db, filtro, PaginacionParams(page=2, size=10))
    listar.assert_called_once_with(db, id_usuario=1, accion="ACTUALIZAR", offset=10, limit=10)
    contar.assert_called_once_with(db, id_usuario=1, accion="ACTUALIZAR")
    assert salida.total_pages == (0 if vacio else 2)
    assert salida.page == 2
    assert len(salida.items) == (0 if vacio else 1)
    db.commit.assert_not_called()
