import hashlib
import json
import re

from sqlalchemy import CheckConstraint, MetaData, UniqueConstraint, column, func, inspect, select, table
from sqlalchemy.engine import URL

from app.core.database import Base
import app.models  # Registrar las 13 tablas en la Base existente.


def url_pruebas(settings):
    if settings.TEST_DB_NAME != "nutrisalud_test_db" or settings.TEST_DB_NAME == settings.DB_NAME:
        raise ValueError("La base de integración debe ser nutrisalud_test_db y distinta de la principal")
    if not settings.TEST_DB_HOST.strip() or not settings.TEST_DB_USER.strip() or not settings.TEST_DB_PASSWORD.get_secret_value():
        raise ValueError("Las credenciales TEST_DB_* deben estar configuradas")
    return URL.create(
        "mysql+pymysql", username=settings.TEST_DB_USER,
        password=settings.TEST_DB_PASSWORD.get_secret_value(), host=settings.TEST_DB_HOST,
        port=settings.TEST_DB_PORT, database=settings.TEST_DB_NAME,
        query={"charset": settings.DB_CHARSET},
    )


def normalizar(valor):
    return re.sub(r"[\s`()]+", "", str(valor).lower()).replace("_utf8mb4", "")


def validar_estructura(connection):
    inspector = inspect(connection)
    nombres = set(Base.metadata.tables)
    assert len(nombres) == 13, "Se esperan los 13 modelos oficiales"
    if not nombres.issubset(inspector.get_table_names()):
        raise ValueError("Faltan tablas oficiales en la base de pruebas")
    reflejadas = MetaData()
    reflejadas.reflect(connection, only=sorted(nombres))
    for nombre, modelo in Base.metadata.tables.items():
        real = reflejadas.tables[nombre]
        assert set(modelo.c.keys()) == set(real.c.keys()), f"Columnas incompatibles: {nombre}"
        for columna in modelo.c:
            actual = real.c[columna.name]
            esperado = re.sub(r"(TINYINT|INTEGER|BIGINT)\(\d+\)", r"\1", str(columna.type.compile(connection.dialect)))
            existente = re.sub(r"(TINYINT|INTEGER|BIGINT)\(\d+\)", r"\1", str(actual.type.compile(connection.dialect)))
            esperado = re.sub(r" (?:CHARACTER SET|COLLATE) \w+", "", esperado)
            existente = re.sub(r" (?:CHARACTER SET|COLLATE) \w+", "", existente)
            assert esperado == existente, f"Tipo incompatible: {nombre}.{columna.name}"
            for atributo in ["charset", "collation"]:
                definido = getattr(columna.type, atributo, None)
                if definido is not None:
                    assert definido == getattr(actual.type, atributo, None), f"Codificación incompatible: {nombre}.{columna.name}"
            assert columna.nullable == actual.nullable, f"Nulabilidad incompatible: {nombre}.{columna.name}"
            assert bool(columna.autoincrement is True or columna is modelo.autoincrement_column) == bool(actual is real.autoincrement_column), f"Autoincremento incompatible: {nombre}.{columna.name}"
            defecto = columna.server_default
            default_real = actual.server_default
            assert normalizar(str(defecto.arg).strip("'") if defecto else None) == normalizar(str(default_real.arg).strip("'") if default_real else None), f"Default incompatible: {nombre}.{columna.name}"
        assert list(modelo.primary_key.columns.keys()) == list(real.primary_key.columns.keys()), f"PK incompatible: {nombre}"
        unicos = {tuple(c.columns.keys()) for c in modelo.constraints if isinstance(c, UniqueConstraint)}
        actuales = {tuple(c.columns.keys()) for c in real.constraints if isinstance(c, UniqueConstraint)}
        actuales.update(tuple(i.columns.keys()) for i in real.indexes if i.unique)
        assert unicos == actuales, f"UNIQUE incompatible: {nombre}"
        assert len(modelo.foreign_keys) == len(real.foreign_keys), f"Cantidad de FK incompatible: {nombre}"
        for fk in modelo.foreign_keys:
            actual = next((c for c in real.foreign_keys if c.parent.name == fk.parent.name), None)
            assert actual is not None and actual.target_fullname == fk.target_fullname, f"FK incompatible: {nombre}"
            assert (actual.ondelete or "RESTRICT") == (fk.ondelete or "RESTRICT"), f"ON DELETE incompatible: {nombre}"
        checks = {c.name: c for c in real.constraints if isinstance(c, CheckConstraint)}
        assert set(checks) == {c.name for c in modelo.constraints if isinstance(c, CheckConstraint)}, f"CHECK incompatibles: {nombre}"
        for check in modelo.constraints:
            if isinstance(check, CheckConstraint):
                assert check.name in checks, f"CHECK ausente: {nombre}"
                # MySQL representa REGEXP como regexp_like; se contrasta con el DDL principal validado.
                if "regexp" not in str(check.sqltext).lower():
                    assert normalizar(check.sqltext) == normalizar(checks[check.name].sqltext), f"CHECK incompatible: {nombre}"
        indices = {i.name: tuple(i.columns.keys()) for i in real.indexes}
        for indice in modelo.indexes:
            assert indices.get(indice.name) == tuple(indice.columns.keys()), f"Índice incompatible: {nombre}"
        assert inspector.get_table_options(nombre)["mysql_engine"] == "InnoDB", f"Motor incompatible: {nombre}"
    restricciones = table("TABLE_CONSTRAINTS", column("CONSTRAINT_SCHEMA"), column("CONSTRAINT_TYPE"),
                          column("ENFORCED"), schema="information_schema")
    activas = connection.scalars(select(restricciones.c.ENFORCED).where(
        restricciones.c.CONSTRAINT_SCHEMA == connection.scalar(select(func.database())),
        restricciones.c.CONSTRAINT_TYPE == "CHECK",
    )).all()
    assert len(activas) == 14 and all(valor == "YES" for valor in activas), "Los 14 CHECK deben estar habilitados"
    return reflejadas


def estado_base(engine):
    resultado = {}
    with engine.connect() as connection:
        inspector = inspect(connection)
        for tabla in Base.metadata.sorted_tables:
            digest = hashlib.sha256()
            cantidad = 0
            consulta = select(tabla).order_by(*tabla.primary_key.columns)
            with connection.execute(consulta.execution_options(yield_per=500)) as filas:
                for fila in filas:
                    digest.update(json.dumps(tuple(fila), default=str, ensure_ascii=True).encode())
                    digest.update(b"\n")
                    cantidad += 1
            resultado[tabla.name] = {
                "filas": cantidad, "digest": digest.hexdigest(),
                "columnas": str(inspector.get_columns(tabla.name)),
                "indices": str(inspector.get_indexes(tabla.name)),
                "fk": str(inspector.get_foreign_keys(tabla.name)),
                "checks": str(inspector.get_check_constraints(tabla.name)),
            }
    return resultado
