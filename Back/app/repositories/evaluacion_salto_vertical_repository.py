from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical


def registrar(db: Session, detalle: EvaluacionSaltoVertical) -> EvaluacionSaltoVertical:
    db.add(detalle)
    db.flush()
    return detalle


def buscar_por_evaluacion(db: Session, id_evaluacion: int) -> EvaluacionSaltoVertical | None:
    consulta = select(EvaluacionSaltoVertical).where(EvaluacionSaltoVertical.id_evaluacion == id_evaluacion)
    return db.scalar(consulta.options(joinedload(EvaluacionSaltoVertical.evaluacion)))


def actualizar(db: Session, detalle: EvaluacionSaltoVertical, *, peso_kg: Decimal, alcance_pie_cm: Decimal,
               alcance_salto_cm: Decimal, altura_salto_cm: Decimal, potencia_pico_w: Decimal) -> EvaluacionSaltoVertical:
    detalle.peso_kg = peso_kg
    detalle.alcance_pie_cm = alcance_pie_cm
    detalle.alcance_salto_cm = alcance_salto_cm
    detalle.altura_salto_cm = altura_salto_cm
    detalle.potencia_pico_w = potencia_pico_w
    db.flush()
    return detalle
