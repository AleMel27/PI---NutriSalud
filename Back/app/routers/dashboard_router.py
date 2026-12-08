from typing import Annotated

from fastapi import APIRouter, Query

from app.routers._common import Db, Gestion, Medico, IdIntRuta
from app.schemas.dashboard import DashboardFiltros, DashboardIMC, DashboardSaltoVertical, SeguimientoIndividual
from app.schemas.dashboard_api import DashboardConsulta, DashboardGeneralAPI
from app.schemas.respuestas import RespuestaExitosa
from app.services import dashboard_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/dashboard', tags=['Dashboard'])


def _filtros(consulta: DashboardConsulta) -> DashboardFiltros:
    return DashboardFiltros.model_validate(consulta.model_dump(exclude={'periodo'}))


@router.get('/general', response_model=RespuestaExitosa[DashboardGeneralAPI])
def general(consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Gestion):
    return respuesta_exitosa('Dashboard general', service.general(db, _filtros(consulta), actor=actor, periodo=consulta.periodo))


@router.get('/imc', response_model=RespuestaExitosa[DashboardIMC])
def imc(consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Medico):
    return respuesta_exitosa('Dashboard IMC', service.imc(db, _filtros(consulta), actor=actor, periodo=consulta.periodo))


@router.get('/salto-vertical', response_model=RespuestaExitosa[DashboardSaltoVertical])
def salto_vertical(consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Medico):
    return respuesta_exitosa('Dashboard salto vertical', service.salto_vertical(db, _filtros(consulta), actor=actor, periodo=consulta.periodo))


@router.get('/trabajadores/{id_trabajador}/seguimiento', response_model=RespuestaExitosa[SeguimientoIndividual])
def seguimiento(id_trabajador: IdIntRuta, filtros: Annotated[DashboardFiltros, Query()], db: Db, actor: Medico):
    return respuesta_exitosa('Seguimiento individual', service.seguimiento(db, id_trabajador, filtros, actor=actor))
