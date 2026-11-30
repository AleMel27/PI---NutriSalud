from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.clasificacion_imc import ClasificacionIMC


def buscar_por_id(db: Session, id_clasificacion: int) -> ClasificacionIMC | None:
    return db.get(ClasificacionIMC, id_clasificacion)


def listar(db: Session) -> list[ClasificacionIMC]:
    consulta = select(ClasificacionIMC).order_by(ClasificacionIMC.orden, ClasificacionIMC.id_clasificacion)
    return db.scalars(consulta).all()
