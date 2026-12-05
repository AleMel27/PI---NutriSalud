from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.evaluacion import Evaluacion


def registrar(db: Session, detalle: EvaluacionSaltoVertical) -> EvaluacionSaltoVertical:
    db.add(detalle)
    db.flush()
    return detalle


def buscar_por_evaluacion(db: Session, id_evaluacion: int, *, bloquear: bool = False,
                         incluir_observaciones: bool = True) -> EvaluacionSaltoVertical | None:
    consulta = select(EvaluacionSaltoVertical).where(EvaluacionSaltoVertical.id_evaluacion == id_evaluacion)
    cabecera = joinedload(EvaluacionSaltoVertical.evaluacion)
    if not incluir_observaciones:
        cabecera = cabecera.defer(Evaluacion.observaciones, raiseload=True)
    if bloquear:
        consulta = consulta.with_for_update(of=EvaluacionSaltoVertical).execution_options(populate_existing=True)
    return db.scalar(consulta.options(cabecera))


def actualizar(db: Session, detalle: EvaluacionSaltoVertical, *, peso_kg: Decimal, alcance_pie_cm: Decimal,
               alcance_salto_cm: Decimal, altura_salto_cm: Decimal, potencia_pico_w: Decimal) -> EvaluacionSaltoVertical:
    detalle.peso_kg = peso_kg
    detalle.alcance_pie_cm = alcance_pie_cm
    detalle.alcance_salto_cm = alcance_salto_cm
    detalle.altura_salto_cm = altura_salto_cm
    detalle.potencia_pico_w = potencia_pico_w
    db.flush()
    return detalle
