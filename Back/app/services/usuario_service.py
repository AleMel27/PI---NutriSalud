import re

from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.exceptions import AppError
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.repositories import rol_repository, usuario_repository
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.filtros import UsuarioFiltros
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.schemas.usuario import UsuarioCreate, UsuarioResponse, UsuarioUpdate
from app.services import auditoria_service
from app.utils.paginacion import calcular_offset, construir_paginacion


def _obtener(db: Session, id_usuario: int, *, bloquear: bool = False) -> Usuario:
    if bloquear:
        usuario = usuario_repository.buscar_por_id(db, id_usuario, bloquear=True)
    else:
        usuario = usuario_repository.buscar_por_id(db, id_usuario)
    if usuario is None:
        raise AppError(404, "El usuario no fue encontrado", "USUARIO_NO_ENCONTRADO")
    return usuario


def _autorizar_administrador(db: Session, actor: Usuario):
    estado = inspect(actor, raiseerr=False)
    if estado is None or estado.session is not db or not estado.persistent:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    # Siempre rol común antes que usuarios; identity no carga atributos expirados.
    administrador = rol_repository.buscar_por_nombre(db, RolNombre.ADMINISTRADOR, bloquear=True)
    if administrador is None or administrador.nombre != RolNombre.ADMINISTRADOR:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    actual = usuario_repository.buscar_por_id(db, estado.identity[0], bloquear=True)
    if actual is None or not actual.activo or actual.id_rol != administrador.id_rol:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    return administrador, actual


def _proteger_administracion(db: Session, usuario: Usuario, actor: Usuario,
                            id_administrador: int, nuevo_rol: int, activo: bool) -> None:
    if usuario.id_usuario == actor.id_usuario:
        if not activo:
            raise AppError(403, "No puede desactivar su propia cuenta", "AUTODESACTIVACION_NO_PERMITIDA")
        if nuevo_rol != usuario.id_rol:
            raise AppError(403, "No puede modificar su propio rol", "CAMBIO_ROL_PROPIO_NO_PERMITIDO")
    if usuario.activo and usuario.id_rol == id_administrador and (not activo or nuevo_rol != id_administrador):
        if usuario_repository.buscar_otro_administrador_activo(db, id_administrador, usuario.id_usuario) is None:
            raise AppError(409, "Debe existir al menos un administrador activo", "ULTIMO_ADMINISTRADOR")


def _duplicado(error: IntegrityError) -> AppError | None:
    argumentos = getattr(error.orig, "args", ())
    if len(argumentos) < 2 or argumentos[0] != 1062:
        return None
    indice = re.search(r"for key ['`](?:usuario\.)?(uq_usuario_nombre_usuario|uq_usuario_correo)['`]$", str(argumentos[1]))
    if indice is None:
        return None
    if indice[1] == "uq_usuario_nombre_usuario":
        return AppError(409, "El nombre de usuario ya está registrado", "USUARIO_DUPLICADO")
    return AppError(409, "El correo electrónico ya está registrado", "CORREO_DUPLICADO")


def _confirmar(db: Session, usuario: Usuario, actor: Usuario, accion: str, campos: list[str]) -> UsuarioResponse:
    auditoria_service.registrar(db, AuditoriaCreateInterna(
        id_usuario=actor.id_usuario, accion=accion, entidad="usuario",
        id_entidad=usuario.id_usuario, detalle={"campos": campos},
    ))
    # Los defaults pendientes se obtienen con la sesión válida, antes del commit.
    respuesta = UsuarioResponse.model_validate(usuario)
    db.commit()
    return respuesta


def buscar_por_id(db: Session, id_usuario: int) -> UsuarioResponse:
    return UsuarioResponse.model_validate(_obtener(db, id_usuario))


def listar(db: Session, filtros: UsuarioFiltros, params: PaginacionParams) -> RespuestaPaginada[UsuarioResponse]:
    criterios = filtros.model_dump(exclude_none=True)
    registros = usuario_repository.listar(db, **criterios, offset=calcular_offset(params), limit=params.size)
    total = usuario_repository.contar(db, **criterios)
    items = [UsuarioResponse.model_validate(registro) for registro in registros]
    return construir_paginacion(items, total, params)


def registrar(db: Session, datos: UsuarioCreate, *, actor: Usuario) -> UsuarioResponse:
    try:
        _, actor = _autorizar_administrador(db, actor)
        rol = rol_repository.buscar_por_id(db, datos.id_rol)
        if rol is None:
            raise AppError(404, "El rol seleccionado no existe", "ROL_NO_ENCONTRADO")
        if usuario_repository.buscar_por_nombre_usuario(db, datos.nombre_usuario) is not None:
            raise AppError(409, "El nombre de usuario ya está registrado", "USUARIO_DUPLICADO")
        if usuario_repository.buscar_por_correo(db, str(datos.correo)) is not None:
            raise AppError(409, "El correo electrónico ya está registrado", "CORREO_DUPLICADO")
        usuario = Usuario(
            id_rol=rol.id_rol, nombres=datos.nombres, apellidos=datos.apellidos,
            correo=str(datos.correo), nombre_usuario=datos.nombre_usuario,
            password_hash=security.hash_password(datos.password), activo=datos.activo,
        )
        usuario_repository.registrar(db, usuario)
        return _confirmar(db, usuario, actor, "REGISTRAR", ["id_rol", "nombres", "apellidos", "correo", "nombre_usuario", "activo"])
    except IntegrityError as error:
        db.rollback()
        conflicto = _duplicado(error)
        if conflicto is not None:
            raise conflicto from None
        raise
    except Exception:
        db.rollback()
        raise


def actualizar(db: Session, id_usuario: int, datos: UsuarioUpdate, *, actor: Usuario) -> UsuarioResponse:
    try:
        administrador, actor = _autorizar_administrador(db, actor)
        usuario = actor if id_usuario == actor.id_usuario else _obtener(db, id_usuario, bloquear=True)
        cambios = datos.model_dump(exclude_unset=True)
        if not cambios:
            respuesta = UsuarioResponse.model_validate(usuario)
            db.rollback()
            return respuesta
        _proteger_administracion(db, usuario, actor, administrador.id_rol,
                                cambios.get("id_rol", usuario.id_rol), cambios.get("activo", usuario.activo))
        if "id_rol" in cambios:
            rol = rol_repository.buscar_por_id(db, datos.id_rol)
            if rol is None:
                raise AppError(404, "El rol seleccionado no existe", "ROL_NO_ENCONTRADO")
            usuario.id_rol = rol.id_rol
            usuario.rol = rol
        if "nombre_usuario" in cambios:
            duplicado = usuario_repository.buscar_por_nombre_usuario(db, datos.nombre_usuario)
            if duplicado is not None and duplicado.id_usuario != usuario.id_usuario:
                raise AppError(409, "El nombre de usuario ya está registrado", "USUARIO_DUPLICADO")
            usuario.nombre_usuario = datos.nombre_usuario
        if "correo" in cambios:
            duplicado = usuario_repository.buscar_por_correo(db, str(datos.correo))
            if duplicado is not None and duplicado.id_usuario != usuario.id_usuario:
                raise AppError(409, "El correo electrónico ya está registrado", "CORREO_DUPLICADO")
            usuario.correo = str(datos.correo)
        if "nombres" in cambios:
            usuario.nombres = datos.nombres
        if "apellidos" in cambios:
            usuario.apellidos = datos.apellidos
        if "activo" in cambios:
            usuario.activo = datos.activo
        usuario_repository.actualizar(db, usuario)
        return _confirmar(db, usuario, actor, "ACTUALIZAR", list(cambios))
    except IntegrityError as error:
        db.rollback()
        conflicto = _duplicado(error)
        if conflicto is not None:
            raise conflicto from None
        raise
    except Exception:
        db.rollback()
        raise


def _cambiar_estado(db: Session, id_usuario: int, activo: bool, actor: Usuario) -> UsuarioResponse:
    try:
        administrador, actor = _autorizar_administrador(db, actor)
        usuario = actor if id_usuario == actor.id_usuario else _obtener(db, id_usuario, bloquear=True)
        _proteger_administracion(db, usuario, actor, administrador.id_rol, usuario.id_rol, activo)
        if usuario.activo == activo:
            if activo:
                raise AppError(409, "El usuario ya se encuentra activo", "USUARIO_YA_ACTIVO")
            raise AppError(409, "El usuario se encuentra desactivado", "USUARIO_INACTIVO")
        usuario.activo = activo
        usuario_repository.actualizar(db, usuario)
        return _confirmar(db, usuario, actor, "ACTIVAR" if activo else "DESACTIVAR", ["activo"])
    except Exception:
        db.rollback()
        raise


def activar(db: Session, id_usuario: int, *, actor: Usuario) -> UsuarioResponse:
    return _cambiar_estado(db, id_usuario, True, actor)


def desactivar(db: Session, id_usuario: int, *, actor: Usuario) -> UsuarioResponse:
    return _cambiar_estado(db, id_usuario, False, actor)
