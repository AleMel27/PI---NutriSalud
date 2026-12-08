from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Db, Actor, RegistroTrabajador, Admin, IdIntRuta, TrabajadorConsulta, separar_paginacion
from app.schemas.trabajador import TrabajadorCreate, TrabajadorUpdate, TrabajadorResponse
from app.schemas.filtros import TrabajadorFiltros
from app.schemas.paginacion import RespuestaPaginada
from app.schemas.respuestas import RespuestaExitosa
from app.models.enums import TipoDocumento
from app.schemas._common import Entrada, Texto15
from app.schemas.trabajador import DocumentoMixin
from app.services import trabajador_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/trabajadores', tags=['Trabajadores'])


@router.get('', response_model=RespuestaExitosa[RespuestaPaginada[TrabajadorResponse]])
def listar(consulta: Annotated[TrabajadorConsulta, Query()], db: Db, actor: Actor):
    filtros, params = separar_paginacion(consulta, TrabajadorFiltros)
    return respuesta_exitosa('Listado de trabajadores', service.listar(db, filtros, params))


class DocumentoConsulta(DocumentoMixin, Entrada):
    tipo_documento: TipoDocumento
    numero_documento: Texto15


@router.get('/por-documento', response_model=RespuestaExitosa[TrabajadorResponse])
def buscar_por_documento(consulta: Annotated[DocumentoConsulta, Query()], db: Db, actor: Actor):
    return respuesta_exitosa('Trabajador encontrado', service.buscar_por_documento(db, consulta.tipo_documento, consulta.numero_documento))


@router.get('/{id_trabajador}', response_model=RespuestaExitosa[TrabajadorResponse])
def buscar_por_id(id_trabajador: IdIntRuta, db: Db, actor: Actor):
    return respuesta_exitosa('Trabajador encontrado', service.buscar_por_id(db, id_trabajador))


@router.post('', status_code=201, response_model=RespuestaExitosa[TrabajadorResponse])
def registrar(datos: TrabajadorCreate, db: Db, actor: RegistroTrabajador):
    return respuesta_exitosa('Trabajador registrado', service.registrar(db, datos, actor=actor))


@router.patch('/{id_trabajador}', response_model=RespuestaExitosa[TrabajadorResponse])
def actualizar(id_trabajador: IdIntRuta, datos: TrabajadorUpdate, db: Db, actor: RegistroTrabajador):
    return respuesta_exitosa('Trabajador actualizado', service.actualizar(db, id_trabajador, datos, actor=actor))


@router.patch('/{id_trabajador}/activar', response_model=RespuestaExitosa[TrabajadorResponse])
def activar(id_trabajador: IdIntRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Trabajador activado', service.activar(db, id_trabajador, actor=actor))


@router.patch('/{id_trabajador}/desactivar', response_model=RespuestaExitosa[TrabajadorResponse])
def desactivar(id_trabajador: IdIntRuta, db: Db, actor: Admin):
    return respuesta_exitosa('Trabajador desactivado', service.desactivar(db, id_trabajador, actor=actor))
