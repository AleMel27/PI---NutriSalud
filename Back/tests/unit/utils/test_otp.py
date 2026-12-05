import hashlib
import hmac
import json
from unittest.mock import Mock

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.utils import otp


@pytest.fixture
def settings(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", JWT_SECRET_KEY="jwt-ficticia-independiente-de-32-bytes",
                        EMAIL_VERIFICATION_SECRET_KEY="otp-ficticia-independiente-de-32-bytes")
    monkeypatch.setattr(otp, "get_settings", lambda: settings)
    return settings


def test_generacion_criptografica_con_ceros_iniciales(settings, monkeypatch):
    aleatorio = Mock(return_value=7)
    monkeypatch.setattr(otp.secrets, "randbelow", aleatorio)
    codigo = otp.generar_codigo()
    assert isinstance(codigo, SecretStr) and codigo.get_secret_value() == "000007"
    assert "000007" not in repr(codigo)
    aleatorio.assert_called_once_with(10 ** settings.EMAIL_VERIFICATION_CODE_LENGTH)


def test_hmac_usa_clave_otp_y_representacion_inequivoca(settings):
    datos = dict(id_trabajador=3, correo="ficticio@example.com", id_verificacion=7)
    codigo = SecretStr("012345")
    calculado = otp.calcular_hmac(codigo, **datos)
    mensaje = json.dumps(["nutrisalud-otp-v1", 3, datos["correo"], 7, "012345"], ensure_ascii=False, separators=(",", ":")).encode()
    esperado = hmac.new(settings.EMAIL_VERIFICATION_SECRET_KEY.get_secret_value().encode(), mensaje, hashlib.sha256).hexdigest()
    assert calculado == esperado and len(calculado) == 64
    assert calculado != hmac.new(settings.JWT_SECRET_KEY.get_secret_value().encode(), mensaje, hashlib.sha256).hexdigest()


@pytest.mark.parametrize("cambio", [{"id_trabajador": 4}, {"correo": "otra@example.com"}, {"id_verificacion": 8}])
def test_hash_vinculado_a_solicitud(settings, cambio):
    contexto = dict(id_trabajador=3, correo="ficticio@example.com", id_verificacion=7)
    codigo = SecretStr("012345")
    anterior = otp.calcular_hmac(codigo, **contexto)
    assert not otp.verificar_codigo(codigo, anterior, **dict(contexto, **cambio))


def test_comparacion_constante(settings, monkeypatch):
    contexto = dict(id_trabajador=3, correo="ficticio@example.com", id_verificacion=7)
    codigo = SecretStr("012345")
    esperado = otp.calcular_hmac(codigo, **contexto)
    comparar = Mock(wraps=hmac.compare_digest)
    monkeypatch.setattr(otp.hmac, "compare_digest", comparar)
    assert otp.verificar_codigo(codigo, esperado, **contexto)
    assert not otp.verificar_codigo(SecretStr("999999"), esperado, **contexto)
    assert comparar.call_count == 2


@pytest.mark.parametrize("clave", ["", "   ", "corta", "jwt-ficticia-independiente-de-32-bytes"])
def test_clave_insegura_no_se_utiliza(settings, clave):
    settings.EMAIL_VERIFICATION_SECRET_KEY = SecretStr(clave)
    with pytest.raises(ValueError):
        otp.validar_configuracion_otp()


@pytest.mark.parametrize("longitud", [5, 7])
def test_longitud_debe_corresponder_al_schema(settings, longitud):
    settings.EMAIL_VERIFICATION_CODE_LENGTH = longitud
    with pytest.raises(ValidationError):
        otp.validar_configuracion_otp()
    with pytest.raises(ValidationError):
        otp.generar_codigo()


@pytest.mark.parametrize("codigo", ["12345", "1234567", "１２３４５６", 123456, "      "])
def test_no_se_firma_codigo_incompatible(settings, codigo):
    with pytest.raises(ValidationError):
        otp.calcular_hmac(codigo, id_trabajador=3, correo="ficticio@example.com", id_verificacion=7)
