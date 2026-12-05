"""Persistencia V3; el caller valida datos, tiempos, permisos y transacción.

Updates condicionados devuelven filas afectadas y no sincronizan el identity map:
releer con bloquear=True antes de usar una entidad previamente cargada.
"""
from datetime import datetime

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.models.enums import EstadoNotificacion, TipoErrorNotificacion, TipoNotificacion
from app.models.evaluacion import Evaluacion
from app.models.trabajador import Trabajador
from app.models.notificacion_correo import NotificacionCorreo
from app.utils.exclusion_notificaciones import exigir_guardia


def registrar(db: Session, notificacion: NotificacionCorreo) -> NotificacionCorreo:
    db.add(notificacion)
    db.flush()
    return notificacion


def buscar_por_id(db: Session, id_notificacion: int, *, bloquear: bool = False) -> NotificacionCorreo | None:
    if bloquear:
        return db.get(NotificacionCorreo, id_notificacion, with_for_update=True, populate_existing=True)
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
    # Compatibilidad V2; las reservas se finalizan con actualizar_reserva.
    if estado not in (EstadoNotificacion.PENDIENTE, EstadoNotificacion.ENVIADO, EstadoNotificacion.ERROR):
        raise ValueError("Esta operación no administra reservas ni cancelaciones")
    if notificacion.estado in (EstadoNotificacion.PROCESANDO, EstadoNotificacion.ENVIADO, EstadoNotificacion.CANCELADO):
        raise ValueError("La notificación no admite actualización genérica")
    notificacion.estado = estado
    notificacion.intentos = intentos
    notificacion.fecha_envio = fecha_envio
    notificacion.mensaje_error = mensaje_error
    if estado != EstadoNotificacion.ERROR:
        notificacion.tipo_error = None
    db.flush()
    return notificacion


def _disponibles(hasta: datetime, max_intentos: int):
    return and_(
        NotificacionCorreo.reserva_token.is_(None),
        NotificacionCorreo.intentos < max_intentos,
        or_(
            and_(NotificacionCorreo.estado == EstadoNotificacion.PENDIENTE, NotificacionCorreo.intentos == 0),
            and_(NotificacionCorreo.estado == EstadoNotificacion.ERROR,
                 NotificacionCorreo.tipo_error == TipoErrorNotificacion.RECUPERABLE,
                 NotificacionCorreo.fecha_ultimo_intento <= hasta),
        ),
    )


def _cancelables():
    return and_(NotificacionCorreo.reserva_token.is_(None), or_(
        NotificacionCorreo.estado == EstadoNotificacion.PENDIENTE,
        and_(NotificacionCorreo.estado == EstadoNotificacion.ERROR,
             NotificacionCorreo.tipo_error == TipoErrorNotificacion.RECUPERABLE),
    ))


def _listar(db: Session, consulta, limit: int, bloquear: bool):
    consulta = consulta.order_by(NotificacionCorreo.fecha_ultimo_intento, NotificacionCorreo.id_notificacion).limit(limit)
    if bloquear:
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    return db.scalars(consulta).all()


def listar_disponibles(db: Session, *, hasta: datetime, max_intentos: int,
                      limit: int = 10, bloquear: bool = False) -> list[NotificacionCorreo]:
    return _listar(db, select(NotificacionCorreo).where(_disponibles(hasta, max_intentos)), limit, bloquear)


def listar_cancelables(db: Session, id_evaluacion: int, *, limit: int = 10,
                      bloquear: bool = False) -> list[NotificacionCorreo]:
    consulta = select(NotificacionCorreo).where(NotificacionCorreo.id_evaluacion == id_evaluacion, _cancelables())
    return _listar(db, consulta, limit, bloquear)


def listar_reservas_vencidas(db: Session, hasta: datetime, *, limit: int = 10,
                           bloquear: bool = False) -> list[NotificacionCorreo]:
    consulta = select(NotificacionCorreo).where(
        NotificacionCorreo.estado == EstadoNotificacion.PROCESANDO,
        NotificacionCorreo.fecha_ultimo_intento <= hasta,
    )
    return _listar(db, consulta, limit, bloquear)


def cancelar(db: Session, id_notificaciones: list[int], *, id_evaluacion: int) -> int:
    consulta = update(NotificacionCorreo).where(
        NotificacionCorreo.id_notificacion.in_(id_notificaciones),
        NotificacionCorreo.id_evaluacion == id_evaluacion, _cancelables(),
    ).values(estado=EstadoNotificacion.CANCELADO, tipo_error=None)
    return db.execute(consulta.execution_options(synchronize_session=False)).rowcount


def reservar(db: Session, id_notificacion: int, *, reserva_token: str, fecha_intento: datetime,
             reintentar_hasta: datetime, max_intentos: int) -> int:
    exigir_guardia().invalidar_reserva()
    consulta = update(NotificacionCorreo).where(
        NotificacionCorreo.id_notificacion == id_notificacion, _disponibles(reintentar_hasta, max_intentos),
    ).values(estado=EstadoNotificacion.PROCESANDO, reserva_token=reserva_token,
             fecha_ultimo_intento=fecha_intento, intentos=NotificacionCorreo.intentos + 1,
             tipo_error=None, mensaje_error=None, fecha_envio=None)
    return db.execute(consulta.execution_options(synchronize_session=False)).rowcount


def actualizar_reserva(db: Session, id_notificacion: int, *, reserva_token: str, vigente_desde: datetime,
                       estado: EstadoNotificacion, fecha_envio: datetime | None,
                       mensaje_error: str | None, tipo_error: TipoErrorNotificacion | None) -> int:
    exigir_guardia().invalidar_reserva()
    if estado not in (EstadoNotificacion.ENVIADO, EstadoNotificacion.ERROR):
        raise ValueError("La reserva solo admite resultado ENVIADO o ERROR")
    consulta = update(NotificacionCorreo).where(
        NotificacionCorreo.id_notificacion == id_notificacion,
        NotificacionCorreo.estado == EstadoNotificacion.PROCESANDO,
        NotificacionCorreo.reserva_token == reserva_token,
        NotificacionCorreo.fecha_ultimo_intento > vigente_desde,
    ).values(estado=estado, fecha_envio=fecha_envio, mensaje_error=mensaje_error,
             tipo_error=tipo_error, reserva_token=None)
    return db.execute(consulta.execution_options(synchronize_session=False)).rowcount


def marcar_interrumpida(db: Session, id_notificacion: int, *, reserva_token: str,
                       hasta: datetime, mensaje_error: str) -> int:
    exigir_guardia().invalidar_reserva()
    consulta = update(NotificacionCorreo).where(
        NotificacionCorreo.id_notificacion == id_notificacion,
        NotificacionCorreo.estado == EstadoNotificacion.PROCESANDO,
        NotificacionCorreo.reserva_token == reserva_token,
        NotificacionCorreo.fecha_ultimo_intento <= hasta,
    ).values(estado=EstadoNotificacion.ERROR, tipo_error=TipoErrorNotificacion.INCIERTO,
             reserva_token=None, mensaje_error=mensaje_error)
    return db.execute(consulta.execution_options(synchronize_session=False)).rowcount


def buscar_contexto(db: Session, id_notificacion: int):
    consulta = select(NotificacionCorreo.id_evaluacion, Evaluacion.id_trabajador, Trabajador.id_empresa).join(
        Evaluacion, Evaluacion.id_evaluacion == NotificacionCorreo.id_evaluacion).join(
        Trabajador, Trabajador.id_trabajador == Evaluacion.id_trabajador)
    return db.execute(consulta.where(NotificacionCorreo.id_notificacion == id_notificacion)).one_or_none()


def existe_procesando(db: Session, *, id_evaluacion: int | None = None, id_trabajador: int | None = None) -> bool:
    consulta = select(NotificacionCorreo.id_notificacion).where(NotificacionCorreo.estado == EstadoNotificacion.PROCESANDO)
    if id_evaluacion is not None:
        consulta = consulta.where(NotificacionCorreo.id_evaluacion == id_evaluacion)
    if id_trabajador is not None:
        consulta = consulta.join(Evaluacion).where(Evaluacion.id_trabajador == id_trabajador)
    return db.scalar(consulta.limit(1).with_for_update()) is not None


def existe_envio_o_incierto(db: Session, id_evaluacion: int) -> bool:
    consulta = select(NotificacionCorreo.id_notificacion).where(
        NotificacionCorreo.id_evaluacion == id_evaluacion,
        or_(NotificacionCorreo.estado == EstadoNotificacion.ENVIADO,
            and_(NotificacionCorreo.estado == EstadoNotificacion.ERROR,
                 NotificacionCorreo.tipo_error == TipoErrorNotificacion.INCIERTO)),
    )
    return db.scalar(consulta.limit(1).with_for_update()) is not None


def listar_cancelables_destino(db: Session, id_trabajador: int, correo: str, *, limit: int = 100) -> list[int]:
    consulta = select(NotificacionCorreo.id_notificacion).join(Evaluacion).where(
        Evaluacion.id_trabajador == id_trabajador, NotificacionCorreo.correo_destino == correo, _cancelables(),
    ).order_by(NotificacionCorreo.id_notificacion).limit(limit).with_for_update()
    return db.scalars(consulta).all()


def cancelar_destino(db: Session, ids: list[int], *, id_trabajador: int, correo: str) -> int:
    evaluaciones = select(Evaluacion.id_evaluacion).where(Evaluacion.id_trabajador == id_trabajador)
    consulta = update(NotificacionCorreo).where(NotificacionCorreo.id_notificacion.in_(ids),
        NotificacionCorreo.id_evaluacion.in_(evaluaciones), NotificacionCorreo.correo_destino == correo,
        _cancelables()).values(estado=EstadoNotificacion.CANCELADO, tipo_error=None)
    return db.execute(consulta.execution_options(synchronize_session=False)).rowcount
