from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app.routers._common import Db, Gestion, Medico, IdIntRuta
from app.core.exceptions import AppError
from app.services import dashboard_service
from app.utils.reporte_export import exportar, LimiteReporte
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

# Exportación binaria: los tres endpoints JSON anteriores permanecen intactos.

FormatoArchivo = Literal['pdf', 'xlsx']


def _binario(tipo: str, formato: FormatoArchivo, contenido: str) -> Response:
    try:
        archivo = exportar(tipo, formato, contenido)
    except LimiteReporte as exc:
        raise AppError(422, str(exc), 'REPORTE_DEMASIADO_EXTENSO') from None
    media = ('application/pdf' if formato == 'pdf' else
             'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    return Response(content=archivo, media_type=media, headers={
        'Content-Disposition': f'attachment; filename="nutrisalud-{tipo}.{formato}"',
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
    })


@router.get('/general/{formato}', response_class=Response)
def general_archivo(formato: FormatoArchivo, consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Gestion):
    return _binario('general', formato, service.general(db, _filtros(consulta), actor=actor, periodo=consulta.periodo))


@router.get('/imc/{formato}', response_class=Response)
def imc_archivo(formato: FormatoArchivo, consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Medico):
    return _binario('imc', formato, service.imc(db, _filtros(consulta), actor=actor, periodo=consulta.periodo))


@router.get('/salto-vertical/{formato}', response_class=Response)
def salto_archivo(formato: FormatoArchivo, consulta: Annotated[DashboardConsulta, Query()], db: Db, actor: Medico):
    return _binario('salto-vertical', formato, service.salto_vertical(db, _filtros(consulta), actor=actor, periodo=consulta.periodo))


@router.get('/trabajadores/{id_trabajador}/seguimiento/{formato}', response_class=Response)
def seguimiento_archivo(id_trabajador: IdIntRuta, formato: FormatoArchivo, filtros: Annotated[DashboardFiltros, Query()], db: Db, actor: Medico):
    resultado = dashboard_service.seguimiento(db, id_trabajador, filtros, actor=actor)
    return _binario('seguimiento', formato, resultado.model_dump_json())
