"""Notificaciones internas: no exponer estos esquemas como entrada pública."""
import re
from typing import Self
from pydantic import Field, SecretStr, field_validator, model_validator
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalResponse
from app.models.enums import EstadoNotificacion, TipoErrorNotificacion, TipoNotificacion
from app.schemas._common import Entrada, Respuesta, IdBig, Correo, Texto150, Texto255, UIntTiny, Fecha


class NotificacionCorreoBase(Entrada):
    id_evaluacion: IdBig
    correo_destino: Correo
    asunto: Texto150
    tipo: TipoNotificacion = TipoNotificacion.RESULTADO


class NotificacionCorreoCreateInterno(NotificacionCorreoBase):
    """MySQL asigna PENDIENTE, cero intentos y fecha de creación."""


class EstadoCorreoMixin:
    @model_validator(mode="after")
    def validar_estado_envio(self) -> Self:
        if (self.estado == EstadoNotificacion.ENVIADO) != (self.fecha_envio is not None):
            raise ValueError("Solo ENVIADO debe tener fecha_envio y ENVIADO la requiere")
        return self


class NotificacionCorreoEstadoInterno(EstadoCorreoMixin, Entrada):
    estado: EstadoNotificacion
    intentos: UIntTiny
    mensaje_error: Texto255 | None = None
    fecha_envio: Fecha | None = None
    fecha_ultimo_intento: Fecha | None = None
    reserva_token: SecretStr | None = Field(default=None, repr=False, exclude=True)
    tipo_error: TipoErrorNotificacion | None = None

    @field_validator("reserva_token")
    @classmethod
    def validar_token(cls, value):
        if value is not None and re.fullmatch(r"[0-9a-f]{32}", value.get_secret_value()) is None:
            raise ValueError("Token de reserva interno no válido")
        return value

    @model_validator(mode="after")
    def validar_reserva(self) -> Self:
        if self.estado == EstadoNotificacion.PROCESANDO:
            if self.reserva_token is None or self.fecha_ultimo_intento is None or self.intentos == 0:
                raise ValueError("PROCESANDO requiere reserva, fecha e intento iniciado")
        elif self.reserva_token is not None:
            raise ValueError("Solo PROCESANDO admite reserva activa")
        if self.tipo_error is not None and self.estado != EstadoNotificacion.ERROR:
            raise ValueError("Solo ERROR admite tipo_error")
        return self


class NotificacionCorreoResponse(EstadoCorreoMixin, Respuesta):
    id_notificacion: IdBig
    id_evaluacion: IdBig
    correo_destino: Correo
    asunto: Texto150
    tipo: TipoNotificacion
    estado: EstadoNotificacion
    intentos: UIntTiny
    mensaje_error: Texto255 | None
    fecha_creacion: Fecha
    fecha_envio: Fecha | None

    fecha_ultimo_intento: Fecha | None = None


class NotificacionReservaInterna(Entrada):
    """Contexto privado y materializado; nunca utilizar como response_model HTTP."""
    id_notificacion: IdBig
    tipo: TipoNotificacion
    asunto: Texto150
    fecha_ultimo_intento: Fecha
    reserva_token: SecretStr = Field(repr=False, exclude=True)
    correo_destino: Correo = Field(repr=False, exclude=True)
    nombre_trabajador: str = Field(repr=False, exclude=True)
    resultado: EvaluacionIMCResponse | EvaluacionSaltoVerticalResponse = Field(repr=False, exclude=True)
