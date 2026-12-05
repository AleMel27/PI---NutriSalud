from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.repositories import usuario_repository


def comprobar_roles(usuario: Usuario, roles: tuple[RolNombre, ...]) -> Usuario:
    if usuario.rol.nombre not in roles:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    return usuario


def autorizar_actor(db: Session, actor: Usuario, *roles: RolNombre) -> Usuario:
    estado = inspect(actor, raiseerr=False)
    if estado is None or estado.session is not db or not estado.persistent:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    actual = usuario_repository.buscar_para_autorizacion(db, estado.identity[0])
    if actual is None or not actual.activo:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    return comprobar_roles(actual, roles)
