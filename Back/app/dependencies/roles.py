from typing import Annotated

from fastapi import Depends

from app.dependencies.auth import obtener_usuario_actual
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.utils.autorizacion import comprobar_roles


def requerir_roles(*roles: RolNombre | str):
    roles = tuple(RolNombre(rol) for rol in roles)
    def verificar(usuario: Annotated[Usuario, Depends(obtener_usuario_actual)]) -> Usuario:
        return comprobar_roles(usuario, roles)

    return verificar
