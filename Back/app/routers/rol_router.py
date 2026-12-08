from fastapi import APIRouter

from app.routers._common import Admin, Db, IdTinyRuta
from app.schemas.respuestas import RespuestaExitosa
from app.schemas.rol import RolResponse
from app.services import rol_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/roles', tags=['Roles'])


@router.get('', response_model=RespuestaExitosa[list[RolResponse]])
def listar(db: Db, actor: Admin):
    return respuesta_exitosa('Listado de roles', service.listar(db))


@router.get('/{id_rol}', response_model=RespuestaExitosa[RolResponse])
def buscar_por_id(id_rol: IdTinyRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Rol encontrado', service.buscar_por_id(db, id_rol))
