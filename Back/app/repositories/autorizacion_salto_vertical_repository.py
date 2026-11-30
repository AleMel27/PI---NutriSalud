from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical


def registrar(db: Session, autorizacion: AutorizacionSaltoVertical) -> AutorizacionSaltoVertical:
    db.add(autorizacion)
    db.flush()
    return autorizacion


def buscar_por_id(db: Session, id_autorizacion: int) -> AutorizacionSaltoVertical | None:
    return db.get(AutorizacionSaltoVertical, id_autorizacion)


def obtener_ultima(db: Session, id_trabajador: int, *, hasta: datetime | None = None) -> AutorizacionSaltoVertical | None:
    consulta = select(AutorizacionSaltoVertical).where(AutorizacionSaltoVertical.id_trabajador == id_trabajador)
    if hasta is not None:
        consulta = consulta.where(AutorizacionSaltoVertical.fecha_decision <= hasta)
    consulta = consulta.order_by(AutorizacionSaltoVertical.fecha_decision.desc(), AutorizacionSaltoVertical.id_autorizacion.desc())
    return db.scalar(consulta.limit(1))


def listar_historial(db: Session, id_trabajador: int, *, offset: int = 0, limit: int = 10) -> list[AutorizacionSaltoVertical]:
    consulta = select(AutorizacionSaltoVertical).where(AutorizacionSaltoVertical.id_trabajador == id_trabajador)
    consulta = consulta.order_by(AutorizacionSaltoVertical.fecha_decision.desc(), AutorizacionSaltoVertical.id_autorizacion.desc())
    return db.scalars(consulta.offset(offset).limit(limit)).all()
