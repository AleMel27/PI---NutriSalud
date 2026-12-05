import hashlib
import hmac
import json
import secrets

from pydantic import SecretStr, TypeAdapter

from app.core.config import get_settings
from app.schemas.verificacion_correo import CodigoVerificacion

codigo_validator = TypeAdapter(CodigoVerificacion)


def validar_configuracion_otp() -> None:
    settings = get_settings()
    clave = settings.EMAIL_VERIFICATION_SECRET_KEY.get_secret_value()
    if not clave.strip() or len(clave.encode("utf-8")) < 32:
        raise ValueError("OTP requiere una clave segura de al menos 32 bytes")
    if clave == settings.JWT_SECRET_KEY.get_secret_value():
        raise ValueError("OTP requiere una clave independiente de JWT")
    codigo_validator.validate_python("0" * settings.EMAIL_VERIFICATION_CODE_LENGTH)


def generar_codigo() -> SecretStr:
    longitud = get_settings().EMAIL_VERIFICATION_CODE_LENGTH
    codigo = str(secrets.randbelow(10 ** longitud)).zfill(longitud)
    return codigo_validator.validate_python(codigo)


def calcular_hmac(codigo: SecretStr, *, id_trabajador: int, correo: str, id_verificacion: int) -> str:
    validar_configuracion_otp()
    secreto = codigo_validator.validate_python(codigo).get_secret_value()
    datos = json.dumps(["nutrisalud-otp-v1", id_trabajador, correo, id_verificacion, secreto],
                       ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    clave = get_settings().EMAIL_VERIFICATION_SECRET_KEY.get_secret_value().encode("utf-8")
    return hmac.new(clave, datos, hashlib.sha256).hexdigest()


def verificar_codigo(codigo: SecretStr, codigo_hash: str, *, id_trabajador: int, correo: str, id_verificacion: int) -> bool:
    calculado = calcular_hmac(codigo, id_trabajador=id_trabajador, correo=correo, id_verificacion=id_verificacion)
    return hmac.compare_digest(calculado, codigo_hash)
