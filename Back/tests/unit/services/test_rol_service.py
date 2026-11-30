import pytest

from app.core.exceptions import AppError
from app.models.rol import Rol
from app.schemas.rol import RolResponse
from app.services import rol_service as servicio


def test_listar_y_convertir(db, monkeypatch):
    rol = Rol(id_rol=1, nombre="MEDICO_OCUPACIONAL", descripcion=None)
    monkeypatch.setattr(servicio.rol_repository, "listar", lambda session: [rol])
    salida = servicio.listar(db)
    assert salida == [RolResponse.model_validate(rol)]
    db.commit.assert_not_called()


def test_listado_vacio(db, monkeypatch):
    monkeypatch.setattr(servicio.rol_repository, "listar", lambda session: [])
    assert servicio.listar(db) == []


@pytest.mark.parametrize("existe", [True, False])
def test_buscar_por_id(db, monkeypatch, existe):
    rol = Rol(id_rol=1, nombre="MEDICO_OCUPACIONAL", descripcion=None)
    monkeypatch.setattr(servicio.rol_repository, "buscar_por_id", lambda session, identifier: rol if existe else None)
    if existe:
        assert servicio.buscar_por_id(db, 1).id_rol == 1
    else:
        with pytest.raises(AppError) as error:
            servicio.buscar_por_id(db, 1)
        assert (error.value.status_code, error.value.code) == (404, "ROL_NO_ENCONTRADO")
