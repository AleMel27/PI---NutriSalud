"""Contratos locales; envío, HMAC, consumo y transiciones pertenecen al servicio."""
import re
from typing import Annotated, Any, Self

from pydantic import AfterValidator, BeforeValidator, SecretStr, model_validator

from app.models.enums import EstadoVerificacionCorreo
from app.schemas._common import Entrada, Respuesta, IdInt, IdBig, Correo, Fecha, UIntTiny


def secreto_texto(value: Any) -> Any:
    if not isinstance(value, (str, SecretStr)):
        raise ValueError("El secreto debe recibirse como texto")
    return value


def validar_codigo(value: SecretStr) -> SecretStr:
    if re.fullmatch(r"[0-9]{6}", value.get_secret_value()) is None:
        raise ValueError("El código requiere exactamente seis dígitos ASCII")
    return value


def validar_hash(value: SecretStr) -> SecretStr:
    if re.fullmatch(r"[0-9a-fA-F]{64}", value.get_secret_value()) is None:
        raise ValueError("El hash requiere exactamente 64 caracteres hexadecimales")
    return value


CodigoVerificacion = Annotated[SecretStr, BeforeValidator(secreto_texto), AfterValidator(validar_codigo)]
HashVerificacion = Annotated[SecretStr, BeforeValidator(secreto_texto), AfterValidator(validar_hash)]


class VerificacionCorreoSolicitud(Entrada):
    """EmailStr comprueba formato sin DNS; el código comprobará acceso al correo actual."""
    id_trabajador: IdInt
    correo_destino: Correo


class VerificacionCorreoConfirmacion(VerificacionCorreoSolicitud):
    codigo: CodigoVerificacion


class VerificacionCorreoReenvio(VerificacionCorreoSolicitud):
    """Creará una nueva verificación; nunca reactivará un código terminal."""


class VerificacionFechasMixin:
    @model_validator(mode="after")
    def validar_fechas_verificacion(self) -> Self:
        if self.fecha_expiracion <= self.fecha_creacion:
            raise ValueError("La expiración debe ser posterior a la creación")
        if (self.estado == EstadoVerificacionCorreo.VERIFICADO) != (self.fecha_verificacion is not None):
            raise ValueError("Solo VERIFICADO requiere y admite fecha_verificacion")
        if self.fecha_verificacion is not None:
            if not self.fecha_creacion <= self.fecha_verificacion < self.fecha_expiracion:
                raise ValueError("La verificación debe estar entre la creación inclusiva y la expiración exclusiva")
        return self


class VerificacionCorreoEstadoInterno(VerificacionFechasMixin, Entrada):
    """Estado completo, sin asumir estado anterior ni comprobar expiración efectiva."""
    estado: EstadoVerificacionCorreo
    intentos: UIntTiny
    fecha_creacion: Fecha
    fecha_expiracion: Fecha
    fecha_verificacion: Fecha | None = None


class VerificacionCorreoCreateInterno(VerificacionCorreoEstadoInterno):
    """El futuro repositorio extraerá explícitamente el hash con get_secret_value()."""
    id_trabajador: IdInt
    correo_destino: Correo
    codigo_hash: HashVerificacion
    estado: EstadoVerificacionCorreo = EstadoVerificacionCorreo.PENDIENTE
    intentos: UIntTiny = 0


class VerificacionCorreoResponse(VerificacionFechasMixin, Respuesta):
    id_verificacion: IdBig
    id_trabajador: IdInt
    correo_destino: Correo
    estado: EstadoVerificacionCorreo
    intentos: UIntTiny
    fecha_creacion: Fecha
    fecha_expiracion: Fecha
    fecha_verificacion: Fecha | None
