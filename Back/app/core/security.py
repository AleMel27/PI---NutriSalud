from datetime import datetime, timedelta, timezone

import jwt
from pydantic import TypeAdapter
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import get_settings
from app.schemas._common import IdInt, Password

password_hasher = PasswordHash((BcryptHasher(),))
password_validator = TypeAdapter(Password)
user_id_validator = TypeAdapter(IdInt)


def _jwt_settings():
    settings = get_settings()
    key = settings.JWT_SECRET_KEY.get_secret_value()
    if settings.JWT_ALGORITHM != "HS256" or not key.strip() or len(key.encode("utf-8")) < 32:
        raise ValueError("JWT requiere HS256 y una clave segura de al menos 32 bytes")
    if not settings.JWT_ISSUER.strip() or not settings.JWT_AUDIENCE.strip():
        raise ValueError("JWT requiere issuer y audience no vacíos")
    return settings, key


def hash_password(password) -> str:
    try:
        raw = password_validator.validate_python(password).get_secret_value()
        return password_hasher.hash(raw)
    except (ValueError, TypeError, PwdlibError):
        raise ValueError("Contraseña no válida para bcrypt") from None


def verify_password(password, hashed_password) -> bool:
    try:
        raw = password_validator.validate_python(password).get_secret_value()
        return password_hasher.verify(raw, hashed_password)
    except (ValueError, TypeError, PwdlibError):
        return False


def create_access_token(id_usuario: int) -> str:
    settings, key = _jwt_settings()
    try:
        identifier = user_id_validator.validate_python(id_usuario)
    except ValueError:
        raise ValueError("ID de usuario inválido") from None
    now = datetime.now(timezone.utc)
    return jwt.encode({
        "sub": str(identifier), "iat": now,
        "exp": now + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
        "iss": settings.JWT_ISSUER, "aud": settings.JWT_AUDIENCE,
    }, key, algorithm="HS256")


def decode_access_token(token) -> dict | None:
    """Claims verificados o None; configuración insegura produce ValueError."""
    settings, key = _jwt_settings()
    try:
        payload = jwt.decode(
            token, key, algorithms=["HS256"], issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
        identifier = user_id_validator.validate_python(int(payload["sub"]))
        if str(identifier) != payload["sub"]:
            return None
        return payload
    except (jwt.PyJWTError, ValueError, TypeError):
        return None
