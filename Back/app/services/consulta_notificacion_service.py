from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.repositories import notificacion_correo_repository as repository
from app.schemas.filtros import NotificacionFiltros
from app.schemas.notificacion_api import NotificacionResumen
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.utils.autorizacion import autorizar_actor
from app.utils.paginacion import calcular_offset, construir_paginacion


def listar(db: Session, filtros: NotificacionFiltros, params: PaginacionParams,
           *, actor: Usuario) -> RespuestaPaginada[NotificacionResumen]:
    try:
        autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.MEDICO_OCUPACIONAL)
        criterios = filtros.model_dump(exclude_none=True)
        filas = repository.listar(db, **criterios, offset=calcular_offset(params), limit=params.size)
        total = repository.contar(db, **criterios)
        return construir_paginacion([NotificacionResumen.model_validate(f) for f in filas], total, params)
    finally:
        db.rollback()


def buscar_por_id(db: Session, id_notificacion: int, *, actor: Usuario) -> NotificacionResumen:
    try:
        autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.MEDICO_OCUPACIONAL)
        fila = repository.buscar_por_id(db, id_notificacion)
        if fila is None:
            raise AppError(404, 'La notificación no fue encontrada', 'NOTIFICACION_NO_ENCONTRADA')
        return NotificacionResumen.model_validate(fila)
    finally:
        db.rollback()
