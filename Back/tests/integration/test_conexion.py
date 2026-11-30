from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from sqlalchemy import func, inspect, literal_column, select

from app.core.database import Base
from tests.integration.seguridad import url_pruebas, validar_estructura


def test_conexion_y_estructura(motor_pruebas):
    with motor_pruebas.connect() as connection:
        assert connection.scalar(select(func.database())) == "nutrisalud_test_db"
        zona, charset, aislamiento, modo = connection.execute(select(
            literal_column("@@session.time_zone"), literal_column("@@session.character_set_connection"),
            literal_column("@@session.transaction_isolation"), literal_column("@@session.sql_mode"),
        )).one()
        assert zona == "-05:00"
        assert charset == "utf8mb4"
        assert aislamiento == "REPEATABLE-READ"
        assert "STRICT_TRANS_TABLES" in modo or "STRICT_ALL_TABLES" in modo
        assert set(Base.metadata.tables).issubset(inspect(connection).get_table_names())
        assert len(validar_estructura(connection).tables) == 13
    assert motor_pruebas.pool.checkedout() == 0


@pytest.mark.parametrize("cambios", [
    {"TEST_DB_NAME": "nutrisalud_db"}, {"DB_NAME": "nutrisalud_test_db"},
    {"TEST_DB_USER": ""}, {"TEST_DB_HOST": ""}, {"TEST_DB_PASSWORD": SecretStr("")},
])
def test_proteccion_sin_conectar(cambios):
    valores = dict(TEST_DB_NAME="nutrisalud_test_db", DB_NAME="nutrisalud_db", TEST_DB_HOST="localhost",
                   TEST_DB_PORT=3306, TEST_DB_USER="usuario-ficticio", TEST_DB_PASSWORD=SecretStr("clave-ficticia"), DB_CHARSET="utf8mb4")
    valores.update(cambios)
    with pytest.raises(ValueError):
        url_pruebas(SimpleNamespace(**valores))
