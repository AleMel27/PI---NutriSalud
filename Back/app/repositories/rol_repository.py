from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.rol import Rol


def buscar_por_id(db: Session, id_rol: int) -> Rol | None:
    return db.get(Rol, id_rol)


def buscar_por_nombre(db: Session, nombre: str) -> Rol | None:
    return db.scalar(select(Rol).where(Rol.nombre == nombre))


def listar(db: Session) -> list[Rol]:
    return db.scalars(select(Rol).order_by(Rol.id_rol)).all()
