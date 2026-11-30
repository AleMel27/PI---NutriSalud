"""Contratos de autenticación sin generación de tokens ni verificación de claves."""
from typing import Annotated, Literal
from pydantic import Field, StringConstraints
from app.schemas._common import Entrada, Respuesta, Texto40, Password
from app.schemas.usuario import UsuarioResponse


class LoginRequest(Entrada):
    nombre_usuario: Texto40
    password: Password


class TokenResponse(Respuesta):
    access_token: Annotated[str, StringConstraints(min_length=1, pattern=r"\S"), Field(repr=False)]
    token_type: Literal["bearer"] = "bearer"


class AuthResponse(TokenResponse):
    usuario: UsuarioResponse


class CambioPasswordRequest(Entrada):
    password_actual: Password
    password_nuevo: Password
