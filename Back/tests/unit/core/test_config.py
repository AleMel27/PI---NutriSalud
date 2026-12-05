"""Configuración con datos ficticios, sin leer el .env del usuario."""
from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.core.config import BACKEND_ROOT, Settings, get_settings


@pytest.fixture(autouse=True)
def entorno_independiente(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def settings(**values):
    return Settings(_env_file=None, **{"DB_USER": "usuario_ficticio", **values})


def test_configuracion_valida_sin_correo_ni_claves():
    config = settings()
    assert config.APP_NAME == "NutriSalud API"
    assert config.MAIL_ENABLED is False
    assert config.JWT_SECRET_KEY.get_secret_value() == ""
    assert config.EMAIL_VERIFICATION_SECRET_KEY.get_secret_value() == ""
    assert config.TEST_DB_USER == ""
    assert config.MAIL_MAX_RETRIES == 3  # Tres intentos TOTALES.


def test_variables_de_entorno_y_conversion(monkeypatch):
    monkeypatch.setenv("APP_NAME", "API de prueba")
    monkeypatch.setenv("DB_USER", "ficticio")
    monkeypatch.setenv("APP_PORT", "8123")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("MAIL_ENABLED", "False")
    config = Settings(_env_file=None)
    assert config.APP_NAME == "API de prueba"
    assert config.APP_PORT == 8123
    assert config.DEBUG is True
    assert config.MAIL_ENABLED is False


def test_dotenv_utf8_prioridad_y_directorio_estable(tmp_path, monkeypatch):
    file = tmp_path / "prueba.env"
    file.write_text('DB_USER=ficticio\nAPP_NAME=Evaluación Perú\nAPP_PORT=8123\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("APP_PORT", "8124")
    config = Settings(_env_file=file)
    assert config.APP_NAME == "Evaluación Perú"
    assert config.APP_PORT == 8124
    assert Path(Settings.model_config["env_file"]) == BACKEND_ROOT / ".env"
    assert BACKEND_ROOT.is_absolute()


def test_cache_lectura_unica(monkeypatch):
    calls = []
    def construir():
        calls.append(1)
        return settings()
    monkeypatch.setattr("app.core.config.Settings", construir)
    assert get_settings() is get_settings()
    assert calls == [1]


@pytest.mark.parametrize("name", ["APP_NAME", "APP_VERSION", "APP_HOST", "DB_HOST", "DB_NAME", "DB_USER"])
def test_texto_no_vacio(name):
    with pytest.raises(ValidationError):
        settings(**{name: " \t "})


@pytest.mark.parametrize("name", ["APP_PORT", "DB_PORT", "MAIL_PORT", "TEST_DB_PORT"])
@pytest.mark.parametrize("value", [0, 65536, -1])
def test_puertos_invalidos(name, value):
    with pytest.raises(ValidationError):
        settings(**{name: value})


@pytest.mark.parametrize("name", [
    "DB_POOL_SIZE", "DB_POOL_TIMEOUT", "DB_POOL_RECYCLE",
    "JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "DEFAULT_PAGE_SIZE", "MAX_PAGE_SIZE",
    "MAIL_MAX_RETRIES", "MAIL_RETRY_INTERVAL_SECONDS", "MAIL_NOTIFICATION_TARGET_SECONDS",
    "EMAIL_VERIFICATION_EXPIRE_MINUTES", "EMAIL_VERIFICATION_MAX_ATTEMPTS",
    "EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS", "EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR",
])
@pytest.mark.parametrize("value", [0, -1])
def test_configuraciones_positivas(name, value):
    with pytest.raises(ValidationError):
        settings(**{name: value})


def test_overflow_y_paginacion():
    assert settings(DB_MAX_OVERFLOW=0).DB_MAX_OVERFLOW == 0
    with pytest.raises(ValidationError):
        settings(DB_MAX_OVERFLOW=-1)
    with pytest.raises(ValidationError):
        settings(DEFAULT_PAGE_SIZE=11, MAX_PAGE_SIZE=10)


@pytest.mark.parametrize("value", ["/api/v1/", "/"])
def test_prefijo_sin_normalizacion_manual(value):
    assert settings(API_PREFIX=value).API_PREFIX == value


@pytest.mark.parametrize("value", ["api", "", "/api?x", "/api#x", "/api x", "/api\\x", " /v2 "])
def test_prefijo_invalido(value):
    with pytest.raises(ValidationError):
        settings(API_PREFIX=value)


def test_origenes_cors(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:4200"]')
    assert settings().CORS_ORIGINS == ["http://localhost:4200"]
    assert settings(CORS_ORIGINS=["http://localhost:4200"]).CORS_ORIGINS == ["http://localhost:4200"]


@pytest.mark.parametrize("value", ["http://localhost:4200", "http://a,http://b", "[error"])
def test_cors_requiere_json_en_entorno(monkeypatch, value):
    monkeypatch.setenv("CORS_ORIGINS", value)
    with pytest.raises(SettingsError):
        settings()


def test_cors_no_admite_comodin_con_credenciales():
    with pytest.raises(ValidationError):
        settings(CORS_ORIGINS=["*"])


def test_comodin_sin_credenciales_y_lista_vacia():
    assert settings(CORS_ORIGINS=["*"], CORS_ALLOW_CREDENTIALS=False).CORS_ORIGINS == ["*"]
    assert settings(CORS_ORIGINS=[]).CORS_ORIGINS == []


@pytest.mark.parametrize("name,value", [
    ("APP_ENV", "otro"), ("LOG_LEVEL", "TRACE"), ("APP_TIMEZONE", "UTC"),
    ("DB_TIMEZONE", "+00:00"), ("EMAIL_VERIFICATION_CODE_LENGTH", 5),
    ("EMAIL_VERIFICATION_MAX_ATTEMPTS", 256), ("DB_CHARSET", "latin1"),
])
def test_valores_oficiales(name, value):
    with pytest.raises(ValidationError):
        settings(**{name: value})


def test_seis_digitos_desde_entorno(monkeypatch):
    monkeypatch.setenv("EMAIL_VERIFICATION_CODE_LENGTH", "6")
    assert settings().EMAIL_VERIFICATION_CODE_LENGTH == 6


def test_smtp_tls_excluyente_incluso_deshabilitado():
    with pytest.raises(ValidationError):
        settings(MAIL_STARTTLS=True, MAIL_SSL_TLS=True)


@pytest.mark.parametrize("values", [
    {}, {"MAIL_SERVER": "smtp.example.com"},
    {"MAIL_SERVER": "smtp.example.com", "MAIL_FROM": "prueba@example.com"},
    {"MAIL_SERVER": "smtp.example.com", "MAIL_FROM": "prueba@example.com", "MAIL_USERNAME": "ficticio"},
])
def test_smtp_habilitado_datos_faltantes(values):
    with pytest.raises(ValidationError):
        settings(MAIL_ENABLED=True, **values)


@pytest.mark.parametrize("credentials", [True, False])
def test_smtp_habilitado_valido(credentials):
    config = settings(MAIL_ENABLED=True, MAIL_SERVER="smtp.example.com", MAIL_FROM="prueba@example.com",
                      MAIL_USE_CREDENTIALS=credentials, MAIL_USERNAME="ficticio" if credentials else "",
                      MAIL_PASSWORD="clave-ficticia" if credentials else "")
    assert config.MAIL_ENABLED is True


def test_secretos_y_url_con_caracteres_especiales():
    password = "ficticia@:/?#%$ ñ"
    config = settings(DB_PASSWORD=password, JWT_SECRET_KEY="jwt-ficticia", MAIL_PASSWORD="smtp-ficticia",
                      TEST_DB_PASSWORD="test-ficticia", EMAIL_VERIFICATION_SECRET_KEY="hmac-ficticia")
    for value in [password, "jwt-ficticia", "smtp-ficticia", "test-ficticia", "hmac-ficticia"]:
        assert value not in repr(config)
        assert value not in config.model_dump_json()
    url = config.database_url
    assert url.drivername == "mysql+pymysql"
    assert url.password == password
    assert url.username == "usuario_ficticio"
    assert url.host == "localhost"
    assert url.port == 3306
    assert url.database == "nutrisalud_db"
    assert url.query == {"charset": "utf8mb4"}
    assert password not in str(url)


def test_errores_config_no_imprimen_entrada():
    with pytest.raises(ValidationError) as exc:
        settings(DB_PORT="secreto-ficticio")
    assert "secreto-ficticio" not in str(exc.value)


@pytest.mark.parametrize('valor',[0,-1,'invalido'])
def test_caducidad_reserva_debe_ser_positiva(valor):
    with pytest.raises(ValidationError):settings(MAIL_RESERVATION_TIMEOUT_SECONDS=valor)


def test_caducidad_reserva_default_y_configurable():
    assert settings().MAIL_RESERVATION_TIMEOUT_SECONDS==120
    assert settings(MAIL_RESERVATION_TIMEOUT_SECONDS=180).MAIL_RESERVATION_TIMEOUT_SECONDS==180


@pytest.mark.parametrize("valor", [0, -1, "invalido"])
def test_timeout_smtp_rechaza_valores_invalidos(valor):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, DB_USER="sintetico", MAIL_SEND_TIMEOUT_SECONDS=valor)


def test_timeout_smtp_default_y_personalizado():
    assert Settings(_env_file=None, DB_USER="sintetico").MAIL_SEND_TIMEOUT_SECONDS == 30
    assert Settings(_env_file=None, DB_USER="sintetico", MAIL_SEND_TIMEOUT_SECONDS=20).MAIL_SEND_TIMEOUT_SECONDS == 20


@pytest.mark.parametrize('valor',[0,-1,'invalido'])
def test_intervalo_worker_invalido(valor):
    with pytest.raises(ValidationError):settings(MAIL_WORKER_POLL_INTERVAL_SECONDS=valor)


def test_intervalo_worker_default_y_personalizado():
    assert settings().MAIL_WORKER_POLL_INTERVAL_SECONDS==5
    assert settings(MAIL_WORKER_POLL_INTERVAL_SECONDS=10).MAIL_WORKER_POLL_INTERVAL_SECONDS==10
