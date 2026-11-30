from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.repositories import auditoria_repository
from app.schemas.auditoria import AuditoriaCreateInterna, AuditoriaResponse
from app.schemas.filtros import AuditoriaFiltros
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.utils.paginacion import calcular_offset, construir_paginacion


def registrar(db: Session, datos: AuditoriaCreateInterna) -> None:
    # El service de negocio confirma o revierte también esta auditoría.
    auditoria_repository.registrar(db, Auditoria(**datos.model_dump()))


def buscar_por_id(db: Session, id_auditoria: int) -> AuditoriaResponse:
    auditoria = auditoria_repository.buscar_por_id(db, id_auditoria)
    if auditoria is None:
        raise AppError(404, "El recurso solicitado no fue encontrado", "RECURSO_NO_ENCONTRADO")
    return AuditoriaResponse.model_validate(auditoria)


def listar(db: Session, filtros: AuditoriaFiltros, params: PaginacionParams) -> RespuestaPaginada[AuditoriaResponse]:
    criterios = filtros.model_dump(exclude_none=True)
    registros = auditoria_repository.listar(db, **criterios, offset=calcular_offset(params), limit=params.size)
    total = auditoria_repository.contar(db, **criterios)
    items = [AuditoriaResponse.model_validate(registro) for registro in registros]
    return construir_paginacion(items, total, params)
