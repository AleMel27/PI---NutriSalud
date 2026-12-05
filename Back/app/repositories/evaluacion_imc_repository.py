from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.clasificacion_imc import ClasificacionIMC
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion import Evaluacion


def registrar(db: Session, detalle: EvaluacionIMC) -> EvaluacionIMC:
    db.add(detalle)
    db.flush()
    return detalle


def buscar_por_evaluacion(db: Session, id_evaluacion: int, *, bloquear: bool = False,
                         incluir_observaciones: bool = True) -> EvaluacionIMC | None:
    consulta = select(EvaluacionIMC).where(EvaluacionIMC.id_evaluacion == id_evaluacion)
    cabecera = joinedload(EvaluacionIMC.evaluacion)
    if not incluir_observaciones:
        cabecera = cabecera.defer(Evaluacion.observaciones, raiseload=True)
    consulta = consulta.options(cabecera, joinedload(EvaluacionIMC.clasificacion))
    if bloquear:
        consulta = consulta.with_for_update(of=EvaluacionIMC).execution_options(populate_existing=True)
    return db.scalar(consulta)


def actualizar(db: Session, detalle: EvaluacionIMC, *, peso_kg: Decimal, talla_m: Decimal,
               imc: Decimal, clasificacion: ClasificacionIMC) -> EvaluacionIMC:
    detalle.peso_kg = peso_kg
    detalle.talla_m = talla_m
    detalle.imc = imc
    detalle.id_clasificacion = clasificacion.id_clasificacion
    detalle.clasificacion = clasificacion
    db.flush()
    return detalle
