from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.clasificacion_imc import ClasificacionIMC


def buscar_por_id(db: Session, id_clasificacion: int) -> ClasificacionIMC | None:
    return db.get(ClasificacionIMC, id_clasificacion)


def listar(db: Session) -> list[ClasificacionIMC]:
    consulta = select(ClasificacionIMC).order_by(ClasificacionIMC.orden, ClasificacionIMC.id_clasificacion)
    return db.scalars(consulta).all()


def buscar_por_imc(db: Session, imc: Decimal) -> ClasificacionIMC | None:
    """Recibe el IMC ya redondeado; solapamientos lanzan MultipleResultsFound."""
    consulta = select(ClasificacionIMC).where(
        ClasificacionIMC.imc_minimo <= imc, ClasificacionIMC.imc_maximo > imc,
    )
    return db.scalars(consulta.limit(2)).one_or_none()
