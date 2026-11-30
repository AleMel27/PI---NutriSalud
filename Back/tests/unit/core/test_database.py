"""Sesiones y disponibilidad simuladas: ninguna conexión real a MySQL."""
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core import database
from app.core.config import Settings


@pytest.fixture(autouse=True)
def recursos_independientes(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    database.get_engine.cache_clear()
    yield
    monkeypatch.undo()
    database.dispose_engine()


def test_base_unica_y_recursos_diferidos():
    import app.models
    assert len(database.Base.metadata.tables) == 13
    assert all(mapper.class_.metadata is database.Base.metadata for mapper in database.Base.registry.mappers)
    assert database.get_engine.cache_info().currsize == 0
    assert database.SessionLocal.kw.get("bind") is None


def test_configuracion_engine(monkeypatch):
    config = Settings(_env_file=None, DB_USER="ficticio", DB_HOST="localhost", DB_PORT=3306,
                      DB_NAME="ficticia", DB_PASSWORD="clave-ficticia", DB_CHARSET="utf8mb4",
                      DB_POOL_SIZE=3, DB_MAX_OVERFLOW=4, DB_POOL_TIMEOUT=6, DB_POOL_RECYCLE=120)
    create = MagicMock()
    monkeypatch.setattr(database, "get_settings", lambda: config)
    monkeypatch.setattr(database, "create_engine", create)
    assert database.get_engine() is create.return_value
    assert database.get_engine() is create.return_value
    create.assert_called_once_with(config.database_url, pool_size=3, max_overflow=4, pool_timeout=6,
                                   pool_recycle=120, pool_pre_ping=True, echo=False, hide_parameters=True,
                                   connect_args={"init_command": "SET time_zone = '-05:00'",
                                                 "connect_timeout": 5, "read_timeout": 5, "write_timeout": 5})
    create.return_value.connect.assert_not_called()


def test_sessionlocal_sin_conexion_y_configuracion(monkeypatch):
    engine = MagicMock()
    monkeypatch.setattr(database, "get_engine", lambda: engine)
    # La limpieza de esta prueba no necesita el get_engine simulado.
    factory = database.SessionLocal
    assert factory.kw["autoflush"] is False
    assert factory.kw["expire_on_commit"] is True
    assert factory.kw.get("autocommit", False) is False
    first = database.SessionLocal(bind=database.get_engine())
    second = database.SessionLocal(bind=database.get_engine())
    assert isinstance(first, Session)
    assert first is not second
    assert first.bind is engine
    engine.connect.assert_not_called()
    first.close()
    second.close()


def test_get_db_cierra_sin_commit(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(database, "get_engine", MagicMock())
    monkeypatch.setattr(database, "SessionLocal", MagicMock(return_value=session))
    dependency = database.get_db()
    assert next(dependency) is session
    with pytest.raises(StopIteration):
        next(dependency)
    session.close.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_get_db_rollback_y_cierre_en_error(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(database, "get_engine", MagicMock())
    monkeypatch.setattr(database, "SessionLocal", MagicMock(return_value=session))
    dependency = database.get_db()
    next(dependency)
    error = ValueError("fallo de prueba")
    with pytest.raises(ValueError) as exc:
        dependency.throw(error)
    assert exc.value is error
    session.rollback.assert_called_once()
    session.close.assert_called_once()
    session.commit.assert_not_called()


def test_cierre_incluso_si_rollback_falla(monkeypatch):
    session = MagicMock()
    session.rollback.side_effect = RuntimeError("rollback de prueba")
    monkeypatch.setattr(database, "get_engine", MagicMock())
    monkeypatch.setattr(database, "SessionLocal", MagicMock(return_value=session))
    dependency = database.get_db()
    next(dependency)
    with pytest.raises(RuntimeError):
        dependency.throw(ValueError("fallo de prueba"))
    session.close.assert_called_once()


@pytest.mark.parametrize("result,expected", [(1, True), (0, False)])
def test_comprobacion_cierra_conexion(monkeypatch, result, expected):
    engine = MagicMock()
    connection = engine.connect.return_value.__enter__.return_value
    connection.execute.return_value.scalar_one.return_value = result
    monkeypatch.setattr(database, "get_engine", lambda: engine)
    assert database.check_database_connection() is expected
    statement = connection.execute.call_args.args[0]
    assert str(statement) == "SELECT 1"
    engine.connect.return_value.__exit__.assert_called_once()


@pytest.mark.parametrize("stage", ["connect", "execute"])
def test_comprobacion_fallida_saneada(monkeypatch, stage):
    engine = MagicMock()
    error = OperationalError("no mostrar", {}, Exception("clave-ficticia"))
    if stage == "connect":
        engine.connect.side_effect = error
    else:
        connection = engine.connect.return_value.__enter__.return_value
        connection.execute.side_effect = error
    monkeypatch.setattr(database, "get_engine", lambda: engine)
    assert database.check_database_connection() is False
    if stage == "execute":
        engine.connect.return_value.__exit__.assert_called_once()


def test_dispose_no_inicializa(monkeypatch):
    create = MagicMock()
    monkeypatch.setattr(database, "create_engine", create)
    database.dispose_engine()
    create.assert_not_called()


def test_dispose_libera_pool_y_cache(monkeypatch):
    config = Settings(_env_file=None, DB_USER="ficticio")
    create = MagicMock()
    monkeypatch.setattr(database, "get_settings", lambda: config)
    monkeypatch.setattr(database, "create_engine", create)
    engine = database.get_engine()
    database.dispose_engine()
    engine.dispose.assert_called_once()
    assert database.get_engine.cache_info().currsize == 0
    assert database.SessionLocal.kw.get("bind") is None
