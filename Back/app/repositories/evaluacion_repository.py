from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.evaluacion import Evaluacion
from app.models.trabajador import Trabajador


def registrar(db: Session, evaluacion: Evaluacion) -> Evaluacion:
    db.add(evaluacion)
    db.flush()
    return evaluacion


def buscar_por_id(db: Session, id_evaluacion: int) -> Evaluacion | None:
    return db.get(Evaluacion, id_evaluacion)


def _filtrar(consulta, id_trabajador: int | None, id_tipo_evaluacion: int | None,
             id_empresa: int | None, desde: datetime | None, hasta: datetime | None):
    if id_trabajador is not None:
        consulta = consulta.where(Evaluacion.id_trabajador == id_trabajador)
    if id_tipo_evaluacion is not None:
        consulta = consulta.where(Evaluacion.id_tipo_evaluacion == id_tipo_evaluacion)
    if id_empresa is not None:
        consulta = consulta.join(Evaluacion.trabajador).where(Trabajador.id_empresa == id_empresa)
    if desde is not None:
        consulta = consulta.where(Evaluacion.fecha_evaluacion >= desde)
    if hasta is not None:
        consulta = consulta.where(Evaluacion.fecha_evaluacion < hasta)
    return consulta


def listar(db: Session, *, id_trabajador: int | None = None, id_tipo_evaluacion: int | None = None,
           id_empresa: int | None = None, desde: datetime | None = None, hasta: datetime | None = None,
           offset: int = 0, limit: int = 10) -> list[Evaluacion]:
    consulta = _filtrar(select(Evaluacion), id_trabajador, id_tipo_evaluacion, id_empresa, desde, hasta)
    consulta = consulta.order_by(Evaluacion.fecha_evaluacion.desc(), Evaluacion.id_evaluacion.desc())
    return db.scalars(consulta.offset(offset).limit(limit)).all()


def contar(db: Session, *, id_trabajador: int | None = None, id_tipo_evaluacion: int | None = None,
           id_empresa: int | None = None, desde: datetime | None = None, hasta: datetime | None = None) -> int:
    consulta = _filtrar(select(func.count()).select_from(Evaluacion), id_trabajador, id_tipo_evaluacion, id_empresa, desde, hasta)
    return db.scalar(consulta)


def actualizar(db: Session, evaluacion: Evaluacion, *, fecha_evaluacion: datetime,
               observaciones: str | None) -> Evaluacion:
    evaluacion.fecha_evaluacion = fecha_evaluacion
    evaluacion.observaciones = observaciones
    db.flush()
    return evaluacion
