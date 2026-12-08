from app.models.enums import EstadoNotificacion, TipoNotificacion, TipoErrorNotificacion
from app.schemas._common import Respuesta, IdBig, UIntTiny, Fecha


class NotificacionResumen(Respuesta):
    id_notificacion: IdBig
    id_evaluacion: IdBig
    tipo: TipoNotificacion
    estado: EstadoNotificacion
    intentos: UIntTiny
    fecha_creacion: Fecha
    fecha_envio: Fecha | None
    fecha_ultimo_intento: Fecha | None
    tipo_error: TipoErrorNotificacion | None
