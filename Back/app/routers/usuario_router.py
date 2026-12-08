from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Db, Admin, IdIntRuta, UsuarioConsulta, separar_paginacion
from app.schemas.usuario import UsuarioCreate, UsuarioUpdate, UsuarioResponse
from app.schemas.filtros import UsuarioFiltros
from app.schemas.paginacion import RespuestaPaginada
from app.schemas.respuestas import RespuestaExitosa
from app.services import usuario_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/usuarios', tags=['Usuarios'])


@router.get('', response_model=RespuestaExitosa[RespuestaPaginada[UsuarioResponse]])
def listar(consulta: Annotated[UsuarioConsulta, Query()], db: Db, actor: Admin):
    filtros, params = separar_paginacion(consulta, UsuarioFiltros)
    return respuesta_exitosa('Listado de usuarios', service.listar(db, filtros, params))


@router.get('/{id_usuario}', response_model=RespuestaExitosa[UsuarioResponse])
def buscar_por_id(id_usuario: IdIntRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Usuario encontrado', service.buscar_por_id(db, id_usuario))


@router.post('', status_code=201, response_model=RespuestaExitosa[UsuarioResponse])
def registrar(datos: UsuarioCreate, db: Db, actor: Admin):
    return respuesta_exitosa('Usuario registrado', service.registrar(db, datos, actor=actor))


@router.patch('/{id_usuario}', response_model=RespuestaExitosa[UsuarioResponse])
def actualizar(id_usuario: IdIntRuta, datos: UsuarioUpdate, db: Db, actor: Admin):
    return respuesta_exitosa('Usuario actualizado', service.actualizar(db, id_usuario, datos, actor=actor))


@router.patch('/{id_usuario}/activar', response_model=RespuestaExitosa[UsuarioResponse])
def activar(id_usuario: IdIntRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Usuario activado', service.activar(db, id_usuario, actor=actor))


@router.patch('/{id_usuario}/desactivar', response_model=RespuestaExitosa[UsuarioResponse])
def desactivar(id_usuario: IdIntRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Usuario desactivado', service.desactivar(db, id_usuario, actor=actor))
