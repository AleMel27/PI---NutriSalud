from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.routers._common import Db, Gestion, Medico
from app.schemas.dashboard import DashboardFiltros
from app.schemas.dashboard_api import DashboardConsulta
from app.services import reporte_service as service

router = APIRouter(prefix='/reportes', tags=['Reportes'])


def _filtros(consulta: DashboardConsulta) -> DashboardFiltros:
    return DashboardFiltros.model_validate(consulta.model_dump(exclude={'periodo'}))


def _archivo(contenido: str, nombre: str) -> Response:
    return Response(content=contenido, media_type='application/json', headers={
        'Content-Disposition': f'attachment; filename="{nombre}.json"',
        'Cache-Control': 'no-store',
    })


@router.get('/general', response_class=Response, responses={200: {'content': {'application/json': {}}}})
def general(consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Gestion):
    return _archivo(service.general(db, _filtros(consulta), actor=actor, periodo=consulta.periodo), 'nutrisalud-general')


@router.get('/imc', response_class=Response, responses={200: {'content': {'application/json': {}}}})
def imc(consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Medico):
    return _archivo(service.imc(db, _filtros(consulta), actor=actor, periodo=consulta.periodo), 'nutrisalud-imc')


@router.get('/salto-vertical', response_class=Response, responses={200: {'content': {'application/json': {}}}})
def salto_vertical(consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Medico):
    return _archivo(service.salto_vertical(db, _filtros(consulta), actor=actor, periodo=consulta.periodo), 'nutrisalud-salto-vertical')
