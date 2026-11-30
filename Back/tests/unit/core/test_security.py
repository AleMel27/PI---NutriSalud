"""Seguridad aislada: claves ficticias y ninguna conexión a MySQL."""
import base64
import json
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import pytest
from pydantic import SecretStr

from app.core import security
from app.core.config import Settings


@pytest.fixture(autouse=True)
def config(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    settings = Settings(
        _env_file=None, DB_USER="usuario-ficticio", APP_ENV="testing",
        JWT_SECRET_KEY="clave-ficticia-exclusiva-de-pruebas-" * 3,
        JWT_ISSUER="nutrisalud-pruebas", JWT_AUDIENCE="angular-pruebas",
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=17,
    )
    monkeypatch.setattr(security, "get_settings", lambda: settings)
    return settings


@pytest.fixture(scope="module")
def hashed_password():
    return security.hash_password("abcdef")


@pytest.fixture
def claims(config):
    now = int(datetime.now(timezone.utc).timestamp())
    return {"sub": "7", "iat": now - 10, "exp": now + 300,
            "iss": config.JWT_ISSUER, "aud": config.JWT_AUDIENCE}


def test_hash_bcrypt_con_salt_aleatorio(hashed_password):
    other = security.hash_password("abcdef")
    assert hashed_password.startswith("$2b$12$")
    assert len(hashed_password) == 60
    assert hashed_password != "abcdef"
    assert hashed_password != other
    assert bcrypt.checkpw(b"abcdef", hashed_password.encode())
    assert security.verify_password("abcdef", other) is True


@pytest.mark.parametrize("password", ["abcdef", "  abcdef  ", "señorñ", "a" * 72, "ñ" * 36])
def test_password_valida_y_contenido_exacto(password):
    hashed = security.hash_password(password)
    assert bcrypt.checkpw(password.encode("utf-8"), hashed.encode())
    assert security.verify_password(password, hashed) is True
    assert security.verify_password("otra-clave", hashed) is False
    if password != password.strip():
        assert security.verify_password(password.strip(), hashed) is False


@pytest.mark.parametrize("password", ["", "abcde", "      ", "\t\n " * 2, "a" * 73, "ñ" * 37, None, 123, b"abcdef"])
def test_password_invalida_sin_exponer_entradas(password, hashed_password):
    with pytest.raises(ValueError, match="Contraseña no válida para bcrypt") as exc:
        security.hash_password(password)
    assert str(exc.value) == "Contraseña no válida para bcrypt"
    assert security.verify_password(password, hashed_password) is False


def test_secretstr_y_ausencia_de_truncamiento(hashed_password):
    assert security.verify_password(SecretStr("abcdef"), hashed_password) is True
    hashed_72 = security.hash_password("a" * 72)
    assert security.verify_password("a" * 72 + "b", hashed_72) is False
    with pytest.raises(ValueError):
        security.hash_password("a" * 72 + "b")


@pytest.mark.parametrize("hashed", ["", "no-es-bcrypt", "$argon2id$no-reconocido", "$2b$99$" + "A" * 53, None, 123, b"\xff"])
def test_hash_invalido_devuelve_false(hashed):
    assert security.verify_password("abcdef", hashed) is False


@pytest.mark.parametrize("identifier", [1, 4294967295])
def test_token_valido_y_claims_minimos(config, identifier):
    token = security.create_access_token(identifier)
    assert isinstance(token, str)
    assert jwt.get_unverified_header(token) == {"alg": "HS256", "typ": "JWT"}
    payload = security.decode_access_token(token)
    assert payload is not None
    assert set(payload) == {"sub", "iat", "exp", "iss", "aud"}
    assert payload["sub"] == str(identifier)
    assert payload["iss"] == config.JWT_ISSUER
    assert payload["aud"] == config.JWT_AUDIENCE
    assert payload["exp"] - payload["iat"] == 17 * 60
    assert jwt.decode(token, config.JWT_SECRET_KEY.get_secret_value(), algorithms=["HS256"],
                      issuer=config.JWT_ISSUER, audience=config.JWT_AUDIENCE) == payload


def test_fechas_utc_antes_de_serializar(config, monkeypatch):
    encode = jwt.encode
    captured = {}
    def capture(payload, key, **kwargs):
        captured.update(payload)
        return encode(payload, key, **kwargs)
    monkeypatch.setattr(security.jwt, "encode", capture)
    security.create_access_token(7)
    assert captured["iat"].tzinfo is timezone.utc
    assert captured["exp"].tzinfo is timezone.utc
    assert captured["exp"] - captured["iat"] == timedelta(minutes=17)


@pytest.mark.parametrize("identifier", [0, -1, 4294967296, "7", True, None, 1.0])
def test_creacion_rechaza_id_invalido(identifier):
    with pytest.raises(ValueError, match="ID de usuario inválido"):
        security.create_access_token(identifier)


def test_token_vencido_sin_sleep(config, claims):
    claims["iat"] = datetime(2000, 1, 1, tzinfo=timezone.utc)
    claims["exp"] = datetime(2000, 1, 2, tzinfo=timezone.utc)
    token = jwt.encode(claims, config.JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    assert security.decode_access_token(token) is None


def test_token_con_payload_manipulado(config, claims):
    token = jwt.encode(claims, config.JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    header, _, signature = token.split(".")
    claims["sub"] = "8"
    changed = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    assert security.decode_access_token(f"{header}.{changed}.{signature}") is None


@pytest.mark.parametrize("change_config", [False, True])
def test_firma_o_clave_incorrecta(config, claims, change_config):
    other_key = "otra-clave-ficticia-para-pruebas-" * 3
    if change_config:
        token = security.create_access_token(7)
        config.JWT_SECRET_KEY = SecretStr(other_key)
    else:
        token = jwt.encode(claims, other_key, algorithm="HS256")
    assert security.decode_access_token(token) is None


@pytest.mark.parametrize("claim,value", [("iss", "otro-emisor"), ("aud", "otro-destinatario"), ("iat", "no-fecha"), ("exp", "no-fecha")])
def test_claims_invalidos(config, claims, claim, value):
    claims[claim] = value
    token = jwt.encode(claims, config.JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    assert security.decode_access_token(token) is None


def test_token_con_iat_futuro(config, claims):
    claims["iat"] = int(datetime.now(timezone.utc).timestamp()) + 3600
    claims["exp"] = claims["iat"] + 3600
    token = jwt.encode(claims, config.JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    assert security.decode_access_token(token) is None


@pytest.mark.parametrize("algorithm", ["HS384", "none"])
def test_algoritmo_no_permitido_o_sin_firma(config, claims, algorithm):
    key = "" if algorithm == "none" else config.JWT_SECRET_KEY.get_secret_value()
    token = jwt.encode(claims, key, algorithm=algorithm)
    assert security.decode_access_token(token) is None


@pytest.mark.parametrize("claim", ["sub", "iat", "exp", "iss", "aud"])
def test_claim_obligatorio_ausente(config, claims, claim):
    del claims[claim]
    token = jwt.encode(claims, config.JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    assert security.decode_access_token(token) is None


@pytest.mark.parametrize("subject", ["0", "-1", "4294967296", "", "abc", "1.5", "01", "+1", " 1", "١", 7, True, None])
def test_subject_invalido(config, claims, subject):
    claims["sub"] = subject
    token = jwt.encode(claims, config.JWT_SECRET_KEY.get_secret_value(), algorithm="HS256")
    assert security.decode_access_token(token) is None


@pytest.mark.parametrize("token", ["", "no-es-jwt", "a.b.c", None, 123, b"\xff"])
def test_token_vacio_o_malformado(token):
    assert security.decode_access_token(token) is None


@pytest.mark.parametrize("key", ["", "x" * 31, " " * 32, "\t" * 40])
def test_clave_insegura_impide_operaciones_jwt(config, key):
    config.JWT_SECRET_KEY = SecretStr(key)
    with pytest.raises(ValueError, match="JWT requiere HS256 y una clave segura"):
        security.create_access_token(7)
    with pytest.raises(ValueError, match="JWT requiere HS256 y una clave segura"):
        security.decode_access_token("token-ficticio")


def test_longitud_minima_de_clave(config):
    config.JWT_SECRET_KEY = SecretStr("0123456789abcdef" * 2)
    assert security.decode_access_token(security.create_access_token(7))["sub"] == "7"


def test_configuracion_no_admite_otro_algoritmo(config):
    config.JWT_ALGORITHM = "HS384"
    with pytest.raises(ValueError, match="JWT requiere HS256"):
        security.create_access_token(7)
    with pytest.raises(ValueError, match="JWT requiere HS256"):
        security.decode_access_token("token-ficticio")


@pytest.mark.parametrize("field", ["JWT_ISSUER", "JWT_AUDIENCE"])
def test_configuracion_requiere_emisor_y_audiencia(config, field):
    setattr(config, field, "")
    with pytest.raises(ValueError, match="JWT requiere issuer y audience"):
        security.create_access_token(7)
    with pytest.raises(ValueError, match="JWT requiere issuer y audience"):
        security.decode_access_token("token-ficticio")
