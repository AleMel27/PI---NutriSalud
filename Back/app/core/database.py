from functools import lru_cache

from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


# El engine se vincula al crear cada sesión, nunca al importar modelos.
SessionLocal = sessionmaker(autoflush=False, expire_on_commit=True)


@lru_cache(maxsize=1)
def get_engine():
    settings = get_settings()
    return create_engine(
        settings.database_url,
        pool_size=settings.DB_POOL_SIZE, max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT, pool_recycle=settings.DB_POOL_RECYCLE,
        pool_pre_ping=True, echo=False, hide_parameters=True,
        connect_args={"init_command": f"SET time_zone = '{settings.DB_TIMEZONE}'",
                      "connect_timeout": 5, "read_timeout": 5, "write_timeout": 5},
    )


def get_db():
    db = SessionLocal(bind=get_engine())
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_connection() -> bool:
    try:
        with get_engine().connect() as connection:
            return connection.execute(select(1)).scalar_one() == 1
    except SQLAlchemyError:
        return False


def dispose_engine() -> None:
    if get_engine.cache_info().currsize:
        get_engine().dispose()
    get_engine.cache_clear()
