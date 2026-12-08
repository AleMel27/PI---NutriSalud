from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Admin, AuditoriaConsulta, Db, IdBigRuta, separar_paginacion
from app.schemas.auditoria import AuditoriaResponse
from app.schemas.filtros import AuditoriaFiltros
from app.schemas.paginacion import RespuestaPaginada
from app.schemas.respuestas import RespuestaExitosa
from app.services import auditoria_service as service
from app.utils.autorizacion import autorizar_actor
from app.models.enums import RolNombre
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/auditorias', tags=['Auditoría'])


@router.get('', response_model=RespuestaExitosa[RespuestaPaginada[AuditoriaResponse]])
def listar(consulta: Annotated[AuditoriaConsulta, Query()], db: Db, actor: Admin):
    autorizar_actor(db, actor, RolNombre.ADMINISTRADOR)
    filtros, params = separar_paginacion(consulta, AuditoriaFiltros)
    resultado = service.listar(db, filtros, params)
    # El detalle de auditoría puede contener mediciones y motivos de corrección.
    seguro = resultado.model_copy(update={'items': [item.model_copy(update={'detalle': None}) for item in resultado.items]})
    return respuesta_exitosa('Listado de auditorías', seguro)


@router.get('/{id_auditoria}', response_model=RespuestaExitosa[AuditoriaResponse])
def buscar_por_id(id_auditoria: IdBigRuta, db: Db, actor: Admin):
    autorizar_actor(db, actor, RolNombre.ADMINISTRADOR)
    resultado = service.buscar_por_id(db, id_auditoria)
    return respuesta_exitosa('Auditoría encontrada', resultado.model_copy(update={'detalle': None}))
