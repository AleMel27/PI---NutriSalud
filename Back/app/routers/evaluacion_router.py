from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Clinico, Db, EvaluacionConsulta, IdBigRuta, IdIntRuta, separar_paginacion
from app.schemas.evaluacion import EvaluacionResponse
from app.schemas.filtros import EvaluacionFiltros
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.schemas.respuestas import RespuestaExitosa
from app.services import evaluacion_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/evaluaciones', tags=['Evaluaciones'])


@router.get('', response_model=RespuestaExitosa[RespuestaPaginada[EvaluacionResponse]])
def listar(consulta: Annotated[EvaluacionConsulta, Query()], db: Db, actor: Clinico):
    filtros, params = separar_paginacion(consulta, EvaluacionFiltros)
    return respuesta_exitosa('Listado de evaluaciones', service.listar(db, filtros, params, actor=actor))


@router.get('/trabajador/{id_trabajador}/historial', response_model=RespuestaExitosa[RespuestaPaginada[EvaluacionResponse]])
def historial(id_trabajador: IdIntRuta, params: Annotated[PaginacionParams, Query()], db: Db, actor: Clinico):
    return respuesta_exitosa('Historial de evaluaciones', service.historial(db, id_trabajador, params, actor=actor))


@router.get('/{id_evaluacion}', response_model=RespuestaExitosa[EvaluacionResponse])
def buscar_por_id(id_evaluacion: IdBigRuta, db: Db, actor: Clinico):
    return respuesta_exitosa('Evaluación encontrada', service.buscar_por_id(db, id_evaluacion, actor=actor))
