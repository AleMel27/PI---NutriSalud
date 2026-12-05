from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import EmailStr, Field, NonNegativeInt, PositiveInt, SecretStr, StringConstraints, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND_ROOT = Path(__file__).resolve().parents[2]
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env", env_file_encoding="utf-8",
        extra="ignore", case_sensitive=True, hide_input_in_errors=True,
    )
    # Aplicación y FastAPI
    APP_NAME: NonEmpty = "NutriSalud API"
    APP_VERSION: NonEmpty = "0.1.0"
    APP_ENV: Literal["development", "testing", "production"] = "development"
    DEBUG: bool = False
    APP_HOST: NonEmpty = "127.0.0.1"
    APP_PORT: int = Field(default=8000, ge=1, le=65535)
    API_PREFIX: str = Field(default="/api/v1", pattern=r"^/[^\s?#\\]*$")
    # MySQL
    DB_HOST: NonEmpty = Field(default="localhost", repr=False)
    DB_PORT: int = Field(default=3306, ge=1, le=65535)
    DB_NAME: NonEmpty = Field(default="nutrisalud_db", repr=False)
    DB_USER: NonEmpty = Field(repr=False)
    DB_PASSWORD: SecretStr = Field(default="", repr=False)
    DB_CHARSET: Literal["utf8mb4"] = "utf8mb4"
    DB_POOL_SIZE: PositiveInt = 5
    DB_MAX_OVERFLOW: NonNegativeInt = 10
    DB_POOL_TIMEOUT: PositiveInt = 30
    DB_POOL_RECYCLE: PositiveInt = 3600
    # JWT: sin operaciones criptográficas todavía
    JWT_SECRET_KEY: SecretStr = Field(default="", repr=False)
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: PositiveInt = 60
    JWT_ISSUER: str = "nutrisalud"
    JWT_AUDIENCE: str = "nutrisalud-web"
    # CORS: Pydantic Settings lee una lista JSON del entorno
    CORS_ORIGINS: list[str] = ["http://localhost:4200"]
    CORS_ALLOW_CREDENTIALS: bool = True
    # SMTP
    MAIL_ENABLED: bool = False
    MAIL_USERNAME: str = Field(default="", repr=False)
    MAIL_PASSWORD: SecretStr = Field(default="", repr=False)
    MAIL_FROM: EmailStr | Literal[""] = ""
    MAIL_FROM_NAME: str = "NutriSalud"
    MAIL_SERVER: str = ""
    MAIL_PORT: int = Field(default=587, ge=1, le=65535)
    MAIL_STARTTLS: bool = True
    MAIL_SSL_TLS: bool = False
    MAIL_USE_CREDENTIALS: bool = True
    MAIL_VALIDATE_CERTS: bool = True
    # Notificaciones: intentos totales, incluido el inicial
    MAIL_MAX_RETRIES: PositiveInt = 3
    MAIL_RETRY_INTERVAL_SECONDS: PositiveInt = 60
    MAIL_NOTIFICATION_TARGET_SECONDS: PositiveInt = 300
    MAIL_RESERVATION_TIMEOUT_SECONDS: PositiveInt = 120
    MAIL_SEND_TIMEOUT_SECONDS: PositiveInt = 30
    MAIL_WORKER_POLL_INTERVAL_SECONDS: PositiveInt = 5
    # Verificación de correo
    EMAIL_VERIFICATION_SECRET_KEY: SecretStr = Field(default="", repr=False)
    EMAIL_VERIFICATION_CODE_LENGTH: int = Field(default=6, ge=6, le=6)
    EMAIL_VERIFICATION_EXPIRE_MINUTES: PositiveInt = 10
    EMAIL_VERIFICATION_MAX_ATTEMPTS: int = Field(default=5, gt=0, le=255)
    EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS: PositiveInt = 60
    EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR: PositiveInt = 5
    # Paginación y logs
    DEFAULT_PAGE_SIZE: PositiveInt = 10
    MAX_PAGE_SIZE: PositiveInt = 100
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    # Testing
    TEST_DB_HOST: str = Field(default="localhost", repr=False)
    TEST_DB_PORT: int = Field(default=3306, ge=1, le=65535)
    TEST_DB_NAME: str = Field(default="nutrisalud_test_db", repr=False)
    TEST_DB_USER: str = Field(default="", repr=False)
    TEST_DB_PASSWORD: SecretStr = Field(default="", repr=False)
    # Zona horaria
    APP_TIMEZONE: Literal["America/Lima"] = "America/Lima"
    DB_TIMEZONE: Literal["-05:00"] = "-05:00"

    @model_validator(mode="after")
    def validar_coherencia(self):
        if self.MAX_PAGE_SIZE < self.DEFAULT_PAGE_SIZE:
            raise ValueError("MAX_PAGE_SIZE debe ser mayor o igual a DEFAULT_PAGE_SIZE")
        if self.CORS_ALLOW_CREDENTIALS and any("*" in origin for origin in self.CORS_ORIGINS):
            raise ValueError("CORS no admite comodines con credenciales")
        if self.MAIL_STARTTLS and self.MAIL_SSL_TLS:
            raise ValueError("MAIL_STARTTLS y MAIL_SSL_TLS son excluyentes")
        if self.MAIL_ENABLED:
            if not self.MAIL_SERVER.strip() or not self.MAIL_FROM:
                raise ValueError("SMTP requiere MAIL_SERVER y MAIL_FROM")
            if self.MAIL_USE_CREDENTIALS and (not self.MAIL_USERNAME.strip() or not self.MAIL_PASSWORD.get_secret_value().strip()):
                raise ValueError("SMTP requiere credenciales del proveedor")
        return self

    @property
    def database_url(self) -> URL:
        return URL.create(
            "mysql+pymysql", username=self.DB_USER, password=self.DB_PASSWORD.get_secret_value(),
            host=self.DB_HOST, port=self.DB_PORT, database=self.DB_NAME, query={"charset": self.DB_CHARSET},
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
