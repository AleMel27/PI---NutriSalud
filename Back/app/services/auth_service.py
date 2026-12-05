from sqlalchemy.orm import Session

from app.core import security
from app.core.exceptions import AppError
from app.models.usuario import Usuario
from app.repositories import usuario_repository
from app.schemas._common import ahora_peru
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.auth import AuthResponse, CambioPasswordRequest, LoginRequest
from app.schemas.usuario import UsuarioResponse
from app.services import auditoria_service

# Hash público ficticio, con el mismo coste bcrypt; no representa una cuenta.
_HASH_FICTICIO = "$2b$12$fBe8v/VlqeI94NIJRHE5aO1mptyFj8kDtjAC9YjFbEtjyIw1r7Zzm"


def iniciar_sesion(db: Session, datos: LoginRequest) -> AuthResponse:
    try:
        usuario = usuario_repository.buscar_por_nombre_usuario(db, datos.nombre_usuario)
        if usuario is not None:
            db.refresh(usuario, with_for_update=True)
            hash_actual = usuario.password_hash
        else:
            hash_actual = _HASH_FICTICIO
        coincide = security.verify_password(datos.password, hash_actual)
        if usuario is None or not coincide or not usuario.activo:
            raise AppError(401, "Usuario o contraseña incorrectos", "CREDENCIALES_INVALIDAS", headers={"WWW-Authenticate": "Bearer"})
        token = security.create_access_token(usuario.id_usuario)
        usuario.ultimo_acceso = ahora_peru().replace(tzinfo=None, microsecond=0)
        usuario_repository.actualizar(db, usuario)
        auditoria_service.registrar(db, AuditoriaCreateInterna(
            id_usuario=usuario.id_usuario, accion="INICIAR_SESION", entidad="usuario", id_entidad=usuario.id_usuario,
        ))
        respuesta = AuthResponse(access_token=token, usuario=UsuarioResponse.model_validate(usuario))
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise


def cambiar_password(db: Session, usuario: Usuario, datos: CambioPasswordRequest) -> None:
    # La futura dependencia debe aportar el usuario autenticado de esta sesión.
    try:
        db.refresh(usuario, with_for_update=True)
        if not usuario.activo:
            raise AppError(401, "Se requiere autenticación", "NO_AUTENTICADO", headers={"WWW-Authenticate": "Bearer"})
        if not security.verify_password(datos.password_actual, usuario.password_hash):
            raise AppError(400, "La contraseña actual es incorrecta", "PASSWORD_ACTUAL_INCORRECTA")
        if datos.password_actual.get_secret_value() == datos.password_nuevo.get_secret_value():
            raise AppError(400, "La nueva contraseña debe ser diferente de la actual", "PASSWORD_IGUAL")
        usuario.password_hash = security.hash_password(datos.password_nuevo)
        usuario_repository.actualizar(db, usuario)
        auditoria_service.registrar(db, AuditoriaCreateInterna(
            id_usuario=usuario.id_usuario, accion="CAMBIAR_PASSWORD", entidad="usuario", id_entidad=usuario.id_usuario,
        ))
        db.commit()
    except Exception:
        db.rollback()
        raise
