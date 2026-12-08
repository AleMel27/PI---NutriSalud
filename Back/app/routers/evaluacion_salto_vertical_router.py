from fastapi import APIRouter

from app.routers._common import Clinico, Db, IdBigRuta
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalCreate, EvaluacionSaltoVerticalUpdate, EvaluacionSaltoVerticalResponse
from app.schemas.respuestas import RespuestaExitosa
from app.services import evaluacion_salto_vertical_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/evaluaciones/salto-vertical', tags=['Evaluaciones de salto vertical'])


@router.post('', status_code=201, response_model=RespuestaExitosa[EvaluacionSaltoVerticalResponse])
def registrar(datos: EvaluacionSaltoVerticalCreate, db: Db, actor: Clinico):
    return respuesta_exitosa('Evaluación registrada', service.registrar(db, datos, actor=actor))


@router.get('/{id_evaluacion}', response_model=RespuestaExitosa[EvaluacionSaltoVerticalResponse])
def buscar_por_id(id_evaluacion: IdBigRuta, db: Db, actor: Clinico):
    return respuesta_exitosa('Evaluación encontrada', service.buscar_por_id(db, id_evaluacion, actor=actor))


@router.patch('/{id_evaluacion}', response_model=RespuestaExitosa[EvaluacionSaltoVerticalResponse])
def corregir(id_evaluacion: IdBigRuta, datos: EvaluacionSaltoVerticalUpdate, db: Db, actor: Clinico):
    return respuesta_exitosa('Evaluación corregida', service.corregir(db, id_evaluacion, datos, actor=actor))
