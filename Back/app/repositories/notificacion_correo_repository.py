from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import EstadoNotificacion, TipoNotificacion
from app.models.notificacion_correo import NotificacionCorreo


def registrar(db: Session, notificacion: NotificacionCorreo) -> NotificacionCorreo:
    db.add(notificacion)
    db.flush()
    return notificacion


def buscar_por_id(db: Session, id_notificacion: int) -> NotificacionCorreo | None:
    return db.get(NotificacionCorreo, id_notificacion)


def _filtrar(consulta, id_evaluacion: int | None, estado: EstadoNotificacion | None, tipo: TipoNotificacion | None):
    if id_evaluacion is not None:
        consulta = consulta.where(NotificacionCorreo.id_evaluacion == id_evaluacion)
    if estado is not None:
        consulta = consulta.where(NotificacionCorreo.estado == estado)
    if tipo is not None:
        consulta = consulta.where(NotificacionCorreo.tipo == tipo)
    return consulta


def listar(db: Session, *, id_evaluacion: int | None = None, estado: EstadoNotificacion | None = None,
           tipo: TipoNotificacion | None = None, offset: int = 0, limit: int = 10) -> list[NotificacionCorreo]:
    consulta = _filtrar(select(NotificacionCorreo), id_evaluacion, estado, tipo)
    consulta = consulta.order_by(NotificacionCorreo.fecha_creacion, NotificacionCorreo.id_notificacion)
    return db.scalars(consulta.offset(offset).limit(limit)).all()


def contar(db: Session, *, id_evaluacion: int | None = None, estado: EstadoNotificacion | None = None,
           tipo: TipoNotificacion | None = None) -> int:
    consulta = _filtrar(select(func.count()).select_from(NotificacionCorreo), id_evaluacion, estado, tipo)
    return db.scalar(consulta)


def actualizar(db: Session, notificacion: NotificacionCorreo, *, estado: EstadoNotificacion,
               intentos: int, fecha_envio: datetime | None, mensaje_error: str | None) -> NotificacionCorreo:
    notificacion.estado = estado
    notificacion.intentos = intentos
    notificacion.fecha_envio = fecha_envio
    notificacion.mensaje_error = mensaje_error
    db.flush()
    return notificacion
