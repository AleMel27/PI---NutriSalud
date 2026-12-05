from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.enums import EstadoVerificacionCorreo
from app.models.verificacion_correo import VerificacionCorreo


def registrar(db: Session, verificacion: VerificacionCorreo) -> VerificacionCorreo:
    db.add(verificacion)
    db.flush()
    return verificacion


def buscar_por_id(db: Session, id_verificacion: int, *, bloquear: bool = False) -> VerificacionCorreo | None:
    consulta = select(VerificacionCorreo).where(VerificacionCorreo.id_verificacion == id_verificacion)
    if bloquear:
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    return db.scalar(consulta)


def _filtrar(consulta, id_trabajador: int, correo_destino: str | None):
    consulta = consulta.where(VerificacionCorreo.id_trabajador == id_trabajador)
    if correo_destino is not None:
        consulta = consulta.where(VerificacionCorreo.correo_destino == correo_destino)
    return consulta


def obtener_ultima(db: Session, id_trabajador: int, *, correo_destino: str | None = None,
                   bloquear: bool = False) -> VerificacionCorreo | None:
    consulta = _filtrar(select(VerificacionCorreo), id_trabajador, correo_destino)
    consulta = consulta.order_by(VerificacionCorreo.fecha_creacion.desc(), VerificacionCorreo.id_verificacion.desc())
    if bloquear:
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    return db.scalar(consulta.limit(1))


def listar_pendientes(db: Session, id_trabajador: int, *, correo_destino: str | None = None,
                     offset: int = 0, limit: int = 10) -> list[VerificacionCorreo]:
    consulta = _filtrar(select(VerificacionCorreo), id_trabajador, correo_destino)
    consulta = consulta.where(VerificacionCorreo.estado == EstadoVerificacionCorreo.PENDIENTE)
    consulta = consulta.order_by(VerificacionCorreo.fecha_creacion.desc(), VerificacionCorreo.id_verificacion.desc())
    return db.scalars(consulta.offset(offset).limit(limit)).all()


def contar_en_periodo(db: Session, id_trabajador: int, desde: datetime, hasta: datetime,
                      *, correo_destino: str | None = None) -> int:
    consulta = _filtrar(select(func.count()).select_from(VerificacionCorreo), id_trabajador, correo_destino)
    consulta = consulta.where(VerificacionCorreo.fecha_creacion >= desde, VerificacionCorreo.fecha_creacion < hasta)
    return db.scalar(consulta)


def actualizar(db: Session, verificacion: VerificacionCorreo, *, estado: EstadoVerificacionCorreo,
               intentos: int, fecha_verificacion: datetime | None) -> VerificacionCorreo:
    verificacion.estado = estado
    verificacion.intentos = intentos
    verificacion.fecha_verificacion = fecha_verificacion
    db.flush()
    return verificacion


def cancelar_pendientes(db: Session, id_trabajador: int, correo_destino: str | None = None) -> int:
    consulta = _filtrar(select(VerificacionCorreo.id_verificacion), id_trabajador, correo_destino)
    consulta = consulta.where(VerificacionCorreo.estado == EstadoVerificacionCorreo.PENDIENTE)
    ids = db.scalars(consulta.order_by(VerificacionCorreo.id_verificacion).with_for_update()).all()
    if not ids:
        return 0
    actualizacion = update(VerificacionCorreo).where(VerificacionCorreo.id_verificacion.in_(ids))
    actualizacion = actualizacion.values(estado=EstadoVerificacionCorreo.CANCELADO)
    return db.execute(actualizacion.execution_options(synchronize_session="evaluate")).rowcount


def listar_ids_en_periodo(db: Session, id_trabajador: int, desde: datetime, hasta: datetime, limite: int) -> list[int]:
    consulta = select(VerificacionCorreo.id_verificacion).where(
        VerificacionCorreo.id_trabajador == id_trabajador,
        VerificacionCorreo.fecha_creacion >= desde, VerificacionCorreo.fecha_creacion < hasta,
    )
    return db.scalars(consulta.order_by(VerificacionCorreo.id_verificacion).limit(limite).with_for_update()).all()
