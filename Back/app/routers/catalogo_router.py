from fastapi import APIRouter

from app.routers._common import Actor, Db, IdTinyRuta
from app.schemas.clasificacion_imc import ClasificacionIMCResponse
from app.schemas.respuestas import RespuestaExitosa
from app.schemas.tipo_evaluacion import TipoEvaluacionResponse
from app.services import catalogo_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/catalogos', tags=['Catálogos'])


@router.get('/tipos-evaluacion', response_model=RespuestaExitosa[list[TipoEvaluacionResponse]])
def listar_tipos(db: Db, actor: Actor):
    return respuesta_exitosa('Tipos de evaluación', service.listar_tipos(db))


@router.get('/tipos-evaluacion/{id_tipo_evaluacion}', response_model=RespuestaExitosa[TipoEvaluacionResponse])
def buscar_tipo(id_tipo_evaluacion: IdTinyRuta, db: Db, actor: Actor):
    return respuesta_exitosa('Tipo de evaluación', service.buscar_tipo(db, id_tipo_evaluacion))


@router.get('/clasificaciones-imc', response_model=RespuestaExitosa[list[ClasificacionIMCResponse]])
def listar_clasificaciones(db: Db, actor: Actor):
    return respuesta_exitosa('Clasificaciones IMC', service.listar_clasificaciones(db))


@router.get('/clasificaciones-imc/{id_clasificacion}', response_model=RespuestaExitosa[ClasificacionIMCResponse])
def buscar_clasificacion(id_clasificacion: IdTinyRuta, db: Db, actor: Actor):
    return respuesta_exitosa('Clasificación IMC', service.buscar_clasificacion(db, id_clasificacion))
