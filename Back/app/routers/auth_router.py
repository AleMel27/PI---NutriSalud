from fastapi import APIRouter

from app.models.enums import RolNombre
from app.routers._common import Actor, Db
from app.schemas.auth import AuthResponse, CambioPasswordRequest, LoginRequest
from app.schemas.respuestas import RespuestaExitosa
from app.schemas.usuario import UsuarioResponse
from app.services import auth_service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/auth', tags=['Autenticación'])


class PerfilResponse(UsuarioResponse):
    rol: RolNombre


@router.post('/login', response_model=RespuestaExitosa[AuthResponse])
def iniciar_sesion(datos: LoginRequest, db: Db):
    return respuesta_exitosa('Sesión iniciada', auth_service.iniciar_sesion(db, datos))


@router.get('/me', response_model=RespuestaExitosa[PerfilResponse])
def perfil(actor: Actor):
    datos = UsuarioResponse.model_validate(actor).model_dump()
    return respuesta_exitosa('Perfil del usuario', PerfilResponse(**datos, rol=actor.rol.nombre))


@router.patch('/password', response_model=RespuestaExitosa[None])
def cambiar_password(datos: CambioPasswordRequest, db: Db, actor: Actor):
    auth_service.cambiar_password(db, actor, datos)
    return respuesta_exitosa('Contraseña actualizada')
