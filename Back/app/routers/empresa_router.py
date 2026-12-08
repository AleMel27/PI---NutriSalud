from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Db, Actor, Admin, IdIntRuta, EmpresaConsulta, separar_paginacion
from app.schemas.empresa import EmpresaCreate, EmpresaUpdate, EmpresaResponse
from app.schemas.filtros import EmpresaFiltros
from app.schemas.paginacion import RespuestaPaginada
from app.schemas.respuestas import RespuestaExitosa
from app.schemas._common import Ruc
from app.services import empresa_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/empresas', tags=['Empresas'])


@router.get('', response_model=RespuestaExitosa[RespuestaPaginada[EmpresaResponse]])
def listar(consulta: Annotated[EmpresaConsulta, Query()], db: Db, actor: Actor):
    filtros, params = separar_paginacion(consulta, EmpresaFiltros)
    return respuesta_exitosa('Listado de empresas', service.listar(db, filtros, params))


@router.get('/por-ruc/{ruc}', response_model=RespuestaExitosa[EmpresaResponse])
def buscar_por_ruc(ruc: Ruc, db: Db, actor: Actor):
    return respuesta_exitosa('Empresa encontrada', service.buscar_por_ruc(db, ruc))


@router.get('/{id_empresa}', response_model=RespuestaExitosa[EmpresaResponse])
def buscar_por_id(id_empresa: IdIntRuta, db: Db, actor: Actor):
    return respuesta_exitosa('Empresa encontrada', service.buscar_por_id(db, id_empresa))


@router.post('', status_code=201, response_model=RespuestaExitosa[EmpresaResponse])
def registrar(datos: EmpresaCreate, db: Db, actor: Admin):
    return respuesta_exitosa('Empresa registrada', service.registrar(db, datos, actor=actor))


@router.patch('/{id_empresa}', response_model=RespuestaExitosa[EmpresaResponse])
def actualizar(id_empresa: IdIntRuta, datos: EmpresaUpdate, db: Db, actor: Admin):
    return respuesta_exitosa('Empresa actualizada', service.actualizar(db, id_empresa, datos, actor=actor))


@router.patch('/{id_empresa}/activar', response_model=RespuestaExitosa[EmpresaResponse])
def activar(id_empresa: IdIntRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Empresa activada', service.activar(db, id_empresa, actor=actor))


@router.patch('/{id_empresa}/desactivar', response_model=RespuestaExitosa[EmpresaResponse])
def desactivar(id_empresa: IdIntRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Empresa desactivada', service.desactivar(db, id_empresa, actor=actor))
