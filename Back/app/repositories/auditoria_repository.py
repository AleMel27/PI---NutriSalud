from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.auditoria import Auditoria


def registrar(db: Session, auditoria: Auditoria) -> Auditoria:
    db.add(auditoria)
    db.flush()
    return auditoria


def buscar_por_id(db: Session, id_auditoria: int) -> Auditoria | None:
    return db.get(Auditoria, id_auditoria)


def _filtrar(consulta, id_usuario: int | None, accion: str | None, entidad: str | None,
             id_entidad: int | None, desde: datetime | None, hasta: datetime | None):
    if id_usuario is not None:
        consulta = consulta.where(Auditoria.id_usuario == id_usuario)
    if accion is not None:
        consulta = consulta.where(Auditoria.accion == accion)
    if entidad is not None:
        consulta = consulta.where(Auditoria.entidad == entidad)
    if id_entidad is not None:
        consulta = consulta.where(Auditoria.id_entidad == id_entidad)
    if desde is not None:
        consulta = consulta.where(Auditoria.fecha >= desde)
    if hasta is not None:
        consulta = consulta.where(Auditoria.fecha < hasta)
    return consulta


def listar(db: Session, *, id_usuario: int | None = None, accion: str | None = None,
           entidad: str | None = None, id_entidad: int | None = None,
           desde: datetime | None = None, hasta: datetime | None = None,
           offset: int = 0, limit: int = 10) -> list[Auditoria]:
    consulta = _filtrar(select(Auditoria), id_usuario, accion, entidad, id_entidad, desde, hasta)
    consulta = consulta.order_by(Auditoria.fecha.desc(), Auditoria.id_auditoria.desc())
    return db.scalars(consulta.offset(offset).limit(limit)).all()


def contar(db: Session, *, id_usuario: int | None = None, accion: str | None = None,
           entidad: str | None = None, id_entidad: int | None = None,
           desde: datetime | None = None, hasta: datetime | None = None) -> int:
    consulta = _filtrar(select(func.count()).select_from(Auditoria), id_usuario, accion, entidad, id_entidad, desde, hasta)
    return db.scalar(consulta)
