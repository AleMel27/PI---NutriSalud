"""Tipos reutilizables: límites técnicos, precisión y políticas de entrada."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import socket

import pytest
from pydantic import SecretStr, TypeAdapter, ValidationError
from app.schemas import _common as common


@pytest.mark.parametrize("tipo,maximo", [
    (common.Texto15, 15), (common.Texto20, 20), (common.Texto30, 30), (common.Texto40, 40),
    (common.Texto50, 50), (common.Texto60, 60), (common.Texto80, 80), (common.Texto100, 100),
    (common.Texto150, 150), (common.Texto200, 200), (common.Texto255, 255), (common.Texto500, 500),
])
def test_textos_longitudes_y_espacios(tipo, maximo):
    adaptador = TypeAdapter(tipo)
    assert adaptador.validate_python("ñ") == "ñ"
    assert adaptador.validate_python("a" * maximo) == "a" * maximo
    assert adaptador.validate_python("  Peña de la Cruz  ") == "Peña de la Cruz"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "\u2003\u00a0", "a" * (maximo + 1), None]:
        with pytest.raises(ValidationError) as error:
            adaptador.validate_python(valor)
        assert error.value.errors(include_input=False)[0]["loc"] == ()


@pytest.mark.parametrize("tipo,minimo,maximo", [
    (common.IdTiny, 1, 255), (common.IdInt, 1, 4294967295),
    (common.IdBig, 1, 18446744073709551615), (common.UIntTiny, 0, 255),
])
def test_identificadores_y_contadores(tipo, minimo, maximo):
    adaptador = TypeAdapter(tipo)
    assert adaptador.validate_python(minimo) == minimo
    assert adaptador.validate_python(maximo) == maximo
    for valor in [minimo - 1, -1, maximo + 1, True, False, "1", 1.0, Decimal("1"), None]:
        with pytest.raises(ValidationError) as error:
            adaptador.validate_python(valor)
        assert error.value.errors(include_input=False)[0]["loc"] == ()


@pytest.mark.parametrize("valor", ["", "abcde", "      ", "\t" * 6, "\n" * 6, "a" * 73, "ñ" * 37, 123456, None])
def test_password_invalida(valor):
    with pytest.raises(ValidationError) as error:
        TypeAdapter(common.Password).validate_python(valor)
    assert error.value.errors(include_input=False)[0]["loc"] == ()


@pytest.mark.parametrize("valor", ["abcdef", "abcdefg", "a" * 72, "ñ" * 36, "ñ" * 35 + "ab", "  ab  ", "ñ\t ab\n"])
def test_password_preservada_y_protegida(valor):
    secreto = TypeAdapter(common.Password).validate_python(valor)
    assert isinstance(secreto, SecretStr)
    assert secreto.get_secret_value() == valor
    assert valor not in repr(secreto)
    assert valor not in TypeAdapter(common.Password).dump_json(secreto).decode()


@pytest.mark.parametrize("correo", [
    "persona@gmail.com", "persona@outlook.com", "persona@hotmail.com", "persona@yahoo.com",
    "persona@empresa.pe", "a" * 60 + "@" + "b" * 55 + ".com",
])
def test_correos_validos_sin_dns(monkeypatch, correo):
    def red_prohibida(*args, **kwargs):
        raise AssertionError("EmailStr no debe consultar DNS ni red")
    monkeypatch.setattr(socket, "getaddrinfo", red_prohibida)
    assert TypeAdapter(common.Correo).validate_python(correo) == correo


def test_correo_normaliza_dominio_y_espacios_exteriores():
    assert TypeAdapter(common.Correo).validate_python("  Persona@EMPRESA.PE  ") == "Persona@empresa.pe"


@pytest.mark.parametrize("correo", ["", " ", "personaempresa.pe", "persona@", "persona@invalido",
    "per sona@empresa.pe", "persona@em presa.pe", 123, None,
    "a" * 60 + "@" + "b" * 56 + ".com"])
def test_correos_invalidos(correo):
    with pytest.raises(ValidationError) as error:
        TypeAdapter(common.Correo).validate_python(correo)
    assert error.value.errors(include_input=False)[0]["loc"] == ()


@pytest.mark.parametrize("tipo,minimo,maximo,escala", [
    (common.Peso, "20.00", "300.00", 2), (common.Talla, "1.00", "2.50", 2),
    (common.AlcancePie, "100.0", "350.0", 1), (common.AlcanceSalto, "100.0", "500.0", 1),
    (common.AlturaSalto, "0.1", "150.0", 1),
    (common.Decimal52, "-999.99", "999.99", 2), (common.Decimal51, "-9999.9", "9999.9", 1),
    (common.Decimal82, "-999999.99", "999999.99", 2),
])
def test_decimales_limites_y_precision(tipo, minimo, maximo, escala):
    adaptador = TypeAdapter(tipo)
    assert adaptador.validate_python(minimo) == Decimal(minimo)
    assert adaptador.validate_python(maximo) == Decimal(maximo)
    paso = Decimal("0.01") if escala == 2 else Decimal("0.1")
    for valor in [Decimal(minimo) - paso, Decimal(maximo) + paso, minimo + "0",
                  "NaN", "Infinity", "-Infinity", True, False, None]:
        with pytest.raises(ValidationError) as error:
            adaptador.validate_python(valor)
        assert error.value.errors(include_input=False)[0]["loc"] == ()


def test_alcance_generico_conserva_limite_de_precision():
    assert TypeAdapter(common.Alcance).validate_python("9999.9") == Decimal("9999.9")
    for valor in ["0", "-1", "10000.0", "1.00"]:
        with pytest.raises(ValidationError):
            TypeAdapter(common.Alcance).validate_python(valor)


@pytest.mark.parametrize("fecha", ["1000-01-01T00:00:00", "2024-02-29T12:00:00", "9999-12-31T23:59:59"])
def test_datetime_valido(fecha):
    resultado = TypeAdapter(common.Fecha).validate_python(fecha)
    assert resultado.tzinfo is None and resultado.microsecond == 0


@pytest.mark.parametrize("fecha", ["0999-12-31T00:00:00", "10000-01-01T00:00:00", "2023-02-29T00:00:00",
    "2026-02-30T00:00:00", "2026-01-01T12:00:00.000001", "2026-01-01T12:00:00-05:00", None])
def test_datetime_invalido(fecha):
    with pytest.raises(ValidationError) as error:
        TypeAdapter(common.Fecha).validate_python(fecha)
    assert error.value.errors(include_input=False)[0]["loc"] == ()


def test_zona_peru_usa_desplazamiento_correcto():
    ahora = common.ahora_peru()
    assert ahora.utcoffset() == timedelta(hours=-5)
    assert ahora.tzinfo is common.ZONA_PERU
    if not common.ZONA_PERU_IANA_DISPONIBLE:
        assert isinstance(common.ZONA_PERU, timezone)


@pytest.mark.parametrize("fecha", [date(1000, 1, 1), date(2024, 2, 29), date(9999, 12, 31)])
def test_date_mysql_limites(fecha):
    assert common.fecha_date_mysql(fecha) == fecha


def test_date_mysql_anterior_al_minimo():
    with pytest.raises(ValueError, match="DATE"):
        common.fecha_date_mysql(date(999, 12, 31))


def test_parcial_rechaza_entrada_que_no_es_objeto():
    from app.schemas.usuario import UsuarioUpdate
    with pytest.raises(ValidationError) as error:
        UsuarioUpdate.model_validate("no es un objeto")
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and detalle["type"] == "model_type"


def test_password_secretstr_conserva_valor():
    original = SecretStr("ñ" * 36)
    resultado = TypeAdapter(common.Password).validate_python(original)
    assert resultado.get_secret_value() == original.get_secret_value()


def test_password_unicode_de_73_bytes_rechazada():
    valor = "ñ" * 36 + "a"
    assert len(valor.encode("utf-8")) == 73
    with pytest.raises(ValidationError):
        TypeAdapter(common.Password).validate_python(valor)
