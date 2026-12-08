from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.repositories import clasificacion_imc_repository, tipo_evaluacion_repository
from app.schemas.clasificacion_imc import ClasificacionIMCResponse
from app.schemas.tipo_evaluacion import TipoEvaluacionResponse


def listar_tipos(db: Session) -> list[TipoEvaluacionResponse]:
    return [TipoEvaluacionResponse.model_validate(x) for x in tipo_evaluacion_repository.listar(db)]


def buscar_tipo(db: Session, id_tipo_evaluacion: int) -> TipoEvaluacionResponse:
    dato = tipo_evaluacion_repository.buscar_por_id(db, id_tipo_evaluacion)
    if dato is None:
        raise AppError(404, 'Tipo de evaluación no encontrado', 'RECURSO_NO_ENCONTRADO')
    return TipoEvaluacionResponse.model_validate(dato)


def listar_clasificaciones(db: Session) -> list[ClasificacionIMCResponse]:
    return [ClasificacionIMCResponse.model_validate(x) for x in clasificacion_imc_repository.listar(db)]


def buscar_clasificacion(db: Session, id_clasificacion: int) -> ClasificacionIMCResponse:
    dato = clasificacion_imc_repository.buscar_por_id(db, id_clasificacion)
    if dato is None:
        raise AppError(404, 'Clasificación IMC no encontrada', 'RECURSO_NO_ENCONTRADO')
    return ClasificacionIMCResponse.model_validate(dato)
