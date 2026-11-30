from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tipo_evaluacion import TipoEvaluacion


def buscar_por_id(db: Session, id_tipo_evaluacion: int) -> TipoEvaluacion | None:
    return db.get(TipoEvaluacion, id_tipo_evaluacion)


def buscar_por_codigo(db: Session, codigo: str) -> TipoEvaluacion | None:
    return db.scalar(select(TipoEvaluacion).where(TipoEvaluacion.codigo == codigo))


def listar(db: Session) -> list[TipoEvaluacion]:
    return db.scalars(select(TipoEvaluacion).order_by(TipoEvaluacion.id_tipo_evaluacion)).all()
