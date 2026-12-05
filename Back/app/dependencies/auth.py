from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.models.usuario import Usuario
from app.repositories import usuario_repository

bearer = HTTPBearer(auto_error=False)


def obtener_usuario_actual(
    request: Request,
    credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> Usuario:
    if credenciales is None:
        if not request.headers.get("Authorization"):
            raise AppError(401, "Se requiere autenticación", "NO_AUTENTICADO", headers={"WWW-Authenticate": "Bearer"})
        raise AppError(401, "La sesión no es válida o ha expirado", "TOKEN_INVALIDO", headers={"WWW-Authenticate": "Bearer"})
    claims = decode_access_token(credenciales.credentials)
    if claims is not None:
        usuario = usuario_repository.buscar_para_autenticacion(db, int(claims["sub"]))
        if usuario is not None and usuario.activo:
            return usuario
    raise AppError(401, "La sesión no es válida o ha expirado", "TOKEN_INVALIDO", headers={"WWW-Authenticate": "Bearer"})
