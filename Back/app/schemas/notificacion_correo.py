"""Notificaciones internas: no exponer estos esquemas como entrada pública."""
from typing import Self
from pydantic import model_validator
from app.models.enums import EstadoNotificacion, TipoNotificacion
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
