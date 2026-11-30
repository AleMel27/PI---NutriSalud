from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.repositories import rol_repository
from app.schemas.rol import RolResponse


def listar(db: Session) -> list[RolResponse]:
    return [RolResponse.model_validate(rol) for rol in rol_repository.listar(db)]


def buscar_por_id(db: Session, id_rol: int) -> RolResponse:
    rol = rol_repository.buscar_por_id(db, id_rol)
    if rol is None:
        raise AppError(404, "El rol seleccionado no existe", "ROL_NO_ENCONTRADO")
    return RolResponse.model_validate(rol)
