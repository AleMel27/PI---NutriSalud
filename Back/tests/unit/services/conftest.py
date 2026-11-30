from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.usuario import Usuario
from app.schemas import paginacion
from tests.unit.datos import USUARIO_RESPUESTA


@pytest.fixture(autouse=True)
def configuracion_paginacion(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", DEFAULT_PAGE_SIZE=10, MAX_PAGE_SIZE=100)
    monkeypatch.setattr(paginacion, "get_settings", lambda: settings)


@pytest.fixture
def db():
    return Mock(spec=Session)


@pytest.fixture
def usuario():
    return Usuario(**USUARIO_RESPUESTA, password_hash="hash-ficticio")
