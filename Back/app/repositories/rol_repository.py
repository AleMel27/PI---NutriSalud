from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.rol import Rol


def buscar_por_id(db: Session, id_rol: int) -> Rol | None:
    return db.get(Rol, id_rol)


def buscar_por_nombre(db: Session, nombre: str, *, bloquear: bool = False) -> Rol | None:
    consulta = select(Rol).where(Rol.nombre == nombre)
    if bloquear:
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    return db.scalar(consulta)


def listar(db: Session) -> list[Rol]:
    return db.scalars(select(Rol).order_by(Rol.id_rol)).all()
