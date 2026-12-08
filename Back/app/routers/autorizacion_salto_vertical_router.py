from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Actor, Db, IdIntRuta, Medico
from app.schemas._common import Fecha
from app.schemas.autorizacion_salto_vertical import (AutorizacionSaltoVerticalCreate,
    AutorizacionSaltoVerticalResponse, AutorizacionSaltoVerticalEstadoResponse,
    AutorizacionSaltoVerticalEstadoResumen, AutorizacionSaltoVerticalHistorial)
from app.schemas.paginacion import PaginacionParams
from app.schemas.respuestas import RespuestaExitosa
from app.services import autorizacion_salto_vertical_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/autorizaciones-salto-vertical', tags=['Autorizaciones médicas'])


@router.post('', status_code=201, response_model=RespuestaExitosa[AutorizacionSaltoVerticalResponse])
def registrar(datos: AutorizacionSaltoVerticalCreate, db: Db, actor: Medico):
    return respuesta_exitosa('Decisión médica registrada', service.registrar(db, datos, actor=actor))


@router.get('/trabajador/{id_trabajador}/estado',
            response_model=RespuestaExitosa[AutorizacionSaltoVerticalEstadoResponse | AutorizacionSaltoVerticalEstadoResumen])
def consultar_estado(id_trabajador: IdIntRuta, db: Db, actor: Actor, hasta: Fecha | None = None):
    return respuesta_exitosa('Estado de autorización', service.consultar_estado(db, id_trabajador, actor=actor, hasta=hasta))


@router.get('/trabajador/{id_trabajador}/historial', response_model=RespuestaExitosa[AutorizacionSaltoVerticalHistorial])
def historial(id_trabajador: IdIntRuta, params: Annotated[PaginacionParams, Query()], db: Db, actor: Medico):
    return respuesta_exitosa('Historial de autorizaciones', service.historial(db, id_trabajador, params, actor=actor))
