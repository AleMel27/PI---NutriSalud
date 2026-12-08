from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Db, Gestion, IdBigRuta, NotificacionConsulta, separar_paginacion
from app.schemas.filtros import NotificacionFiltros
from app.schemas.notificacion_api import NotificacionResumen
from app.schemas.paginacion import RespuestaPaginada
from app.schemas.respuestas import RespuestaExitosa
from app.services import consulta_notificacion_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/notificaciones-correo', tags=['Notificaciones'])


@router.get('', response_model=RespuestaExitosa[RespuestaPaginada[NotificacionResumen]])
def listar(consulta: Annotated[NotificacionConsulta, Query()], db: Db, actor: Gestion):
    filtros, params = separar_paginacion(consulta, NotificacionFiltros)
    return respuesta_exitosa('Listado de notificaciones', service.listar(db, filtros, params, actor=actor))


@router.get('/{id_notificacion}', response_model=RespuestaExitosa[NotificacionResumen])
def buscar_por_id(id_notificacion: IdBigRuta, db: Db, actor: Gestion):
    return respuesta_exitosa('Notificación encontrada', service.buscar_por_id(db, id_notificacion, actor=actor))
