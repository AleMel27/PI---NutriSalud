from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.empresa import Empresa


def buscar_por_id(db: Session, id_empresa: int, *, bloquear: bool = False) -> Empresa | None:
    if bloquear:
        return db.get(Empresa, id_empresa, with_for_update=True, populate_existing=True)
    return db.get(Empresa, id_empresa)


def buscar_por_ruc(db: Session, ruc: str) -> Empresa | None:
    return db.scalar(select(Empresa).where(Empresa.ruc == ruc))


def _filtrar(consulta, busqueda: str | None, activo: bool | None):
    if busqueda is not None:
        consulta = consulta.where(or_(Empresa.razon_social.contains(busqueda, autoescape=True),
                                      Empresa.ruc.contains(busqueda, autoescape=True)))
    if activo is not None:
        consulta = consulta.where(Empresa.activo == activo)
    return consulta


def listar(db: Session, *, busqueda: str | None = None, activo: bool | None = None,
           offset: int = 0, limit: int = 10) -> list[Empresa]:
    consulta = _filtrar(select(Empresa), busqueda, activo)
    return db.scalars(consulta.order_by(Empresa.id_empresa).offset(offset).limit(limit)).all()


def contar(db: Session, *, busqueda: str | None = None, activo: bool | None = None) -> int:
    consulta = _filtrar(select(func.count()).select_from(Empresa), busqueda, activo)
    return db.scalar(consulta)


def registrar(db: Session, empresa: Empresa) -> Empresa:
    db.add(empresa)
    db.flush()
    return empresa


def actualizar(db: Session, empresa: Empresa) -> Empresa:
    db.flush()
    return empresa
