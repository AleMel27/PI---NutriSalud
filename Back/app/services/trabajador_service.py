from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import RolNombre, TipoDocumento
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import empresa_repository, trabajador_repository, verificacion_correo_repository
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.filtros import TrabajadorFiltros
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.schemas.trabajador import TrabajadorCreate, TrabajadorResponse, TrabajadorUpdate
from app.services import auditoria_service, notificacion_correo_service
from app.utils.autorizacion import autorizar_actor
from app.utils.integridad import es_duplicado
from app.utils.paginacion import calcular_offset, construir_paginacion


def _obtener(db: Session, id_trabajador: int, *, bloquear: bool = False) -> Trabajador:
    trabajador = trabajador_repository.buscar_por_id(db, id_trabajador, bloquear=bloquear)
    if trabajador is None:
        raise AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")
    return trabajador


def _empresa(db: Session, id_empresa: int):
    empresa = empresa_repository.buscar_por_id(db, id_empresa, bloquear=True)
    if empresa is None:
        raise AppError(404, "La empresa seleccionada no existe", "EMPRESA_NO_ENCONTRADA")
    return empresa


def _exigir_empresa_activa(empresa) -> None:
    if not empresa.activo:
        raise AppError(409, "La empresa seleccionada se encuentra desactivada", "EMPRESA_INACTIVA")


def _bloquear(db: Session, id_trabajador: int):
    # La empresa se bloquea antes que el trabajador en todas las escrituras.
    empresa = _empresa(db, _obtener(db, id_trabajador).id_empresa)
    trabajador = _obtener(db, id_trabajador, bloquear=True)
    if trabajador.id_empresa != empresa.id_empresa:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    trabajador.empresa = empresa
    return trabajador, empresa


def _confirmar(db: Session, trabajador: Trabajador, actor: Usuario, accion: str, campos: list[str], *, canceladas: int = 0) -> TrabajadorResponse:
    detalle = {"campos": campos}
    if canceladas:
        detalle["notificaciones_canceladas"] = canceladas
    auditoria_service.registrar(db, AuditoriaCreateInterna(
        id_usuario=actor.id_usuario, accion=accion, entidad="trabajador",
        id_entidad=trabajador.id_trabajador, detalle=detalle,
    ))
    respuesta = TrabajadorResponse.model_validate(trabajador)
    db.commit()
    return respuesta


def buscar_por_id(db: Session, id_trabajador: int) -> TrabajadorResponse:
    return TrabajadorResponse.model_validate(_obtener(db, id_trabajador))


def buscar_por_documento(db: Session, tipo_documento: TipoDocumento, numero_documento: str) -> TrabajadorResponse:
    trabajador = trabajador_repository.buscar_por_documento(db, tipo_documento, numero_documento)
    if trabajador is None:
        raise AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")
    return TrabajadorResponse.model_validate(trabajador)


def listar(db: Session, filtros: TrabajadorFiltros, params: PaginacionParams) -> RespuestaPaginada[TrabajadorResponse]:
    criterios = filtros.model_dump(exclude_none=True)
    registros = trabajador_repository.listar(db, **criterios, offset=calcular_offset(params), limit=params.size)
    total = trabajador_repository.contar(db, **criterios)
    return construir_paginacion([TrabajadorResponse.model_validate(t) for t in registros], total, params)


def registrar(db: Session, datos: TrabajadorCreate, *, actor: Usuario) -> TrabajadorResponse:
    try:
        actor = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR)
        empresa = _empresa(db, datos.id_empresa)
        _exigir_empresa_activa(empresa)
        if trabajador_repository.buscar_por_documento(db, datos.tipo_documento, datos.numero_documento) is not None:
            raise AppError(409, "El documento de identidad ya está registrado", "DOCUMENTO_DUPLICADO")
        if trabajador_repository.buscar_por_correo(db, str(datos.correo)) is not None:
            raise AppError(409, "El correo electrónico ya está registrado para otro trabajador.", "CORREO_DUPLICADO")
        trabajador = Trabajador(**datos.model_dump(), correo_verificado=False, fecha_verificacion_correo=None)
        trabajador.empresa = empresa
        trabajador_repository.registrar(db, trabajador)
        return _confirmar(db, trabajador, actor, "REGISTRAR", list(datos.model_dump()))
    except IntegrityError as error:
        db.rollback()
        if es_duplicado(error, "uq_trabajador_correo"):
            raise AppError(409, "El correo electrónico ya está registrado para otro trabajador.", "CORREO_DUPLICADO") from None
        if es_duplicado(error, "uq_trabajador_documento"):
            raise AppError(409, "El documento de identidad ya está registrado", "DOCUMENTO_DUPLICADO") from None
        raise
    except Exception:
        db.rollback()
        raise


def actualizar(db: Session, id_trabajador: int, datos: TrabajadorUpdate, *, actor: Usuario) -> TrabajadorResponse:
    try:
        actor = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR)
        trabajador, empresa = _bloquear(db, id_trabajador)
        cambios = {campo: valor for campo, valor in datos.model_dump(exclude_unset=True).items()
                   if valor != getattr(trabajador, campo)}
        if "id_empresa" in cambios:
            # Transferencia pendiente: las evaluaciones no conservan empresa histórica.
            raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
        if "activo" in cambios:
            if actor.rol.nombre != RolNombre.ADMINISTRADOR:
                raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
            if datos.activo:
                _exigir_empresa_activa(empresa)
        if not cambios:
            respuesta = TrabajadorResponse.model_validate(trabajador)
            db.rollback()
            return respuesta
        if "tipo_documento" in cambios or "numero_documento" in cambios:
            raise AppError(409, "El documento de identidad no puede modificarse después del registro.", "DOCUMENTO_INMUTABLE")
        canceladas = 0
        if "correo" in cambios:
            duplicado = trabajador_repository.buscar_por_correo(db, str(datos.correo))
            if duplicado is not None and duplicado.id_trabajador != id_trabajador:
                raise AppError(409, "El correo electrónico ya está registrado para otro trabajador.", "CORREO_DUPLICADO")
            canceladas = notificacion_correo_service.cancelar_por_cambio_correo(db, id_trabajador, trabajador.correo)
            verificacion_correo_repository.cancelar_pendientes(db, id_trabajador, trabajador.correo)
            trabajador.correo = str(datos.correo)
            trabajador.correo_verificado = False
            trabajador.fecha_verificacion_correo = None
        trabajador.nombres = cambios.get("nombres", trabajador.nombres)
        trabajador.apellidos = cambios.get("apellidos", trabajador.apellidos)
        trabajador.fecha_nacimiento = cambios.get("fecha_nacimiento", trabajador.fecha_nacimiento)
        trabajador.sexo = cambios.get("sexo", trabajador.sexo)
        trabajador.telefono = cambios.get("telefono", trabajador.telefono)
        trabajador.cargo = cambios.get("cargo", trabajador.cargo)
        trabajador.area = cambios.get("area", trabajador.area)
        trabajador.activo = cambios.get("activo", trabajador.activo)
        trabajador_repository.actualizar(db, trabajador)
        return _confirmar(db, trabajador, actor, "ACTUALIZAR", list(cambios), canceladas=canceladas)
    except IntegrityError as error:
        db.rollback()
        if es_duplicado(error, "uq_trabajador_correo"):
            raise AppError(409, "El correo electrónico ya está registrado para otro trabajador.", "CORREO_DUPLICADO") from None
        if es_duplicado(error, "uq_trabajador_documento"):
            raise AppError(409, "El documento de identidad ya está registrado", "DOCUMENTO_DUPLICADO") from None
        raise
    except Exception:
        db.rollback()
        raise


def _cambiar_estado(db: Session, id_trabajador: int, activo: bool, actor: Usuario) -> TrabajadorResponse:
    try:
        actor = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR)
        trabajador, empresa = _bloquear(db, id_trabajador)
        if trabajador.activo == activo:
            if activo:
                raise AppError(409, "El trabajador ya se encuentra activo", "TRABAJADOR_YA_ACTIVO")
            raise AppError(409, "El trabajador se encuentra desactivado", "TRABAJADOR_INACTIVO")
        if activo:
            _exigir_empresa_activa(empresa)
        trabajador.activo = activo
        trabajador_repository.actualizar(db, trabajador)
        return _confirmar(db, trabajador, actor, "ACTIVAR" if activo else "DESACTIVAR", ["activo"])
    except Exception:
        db.rollback()
        raise


def activar(db: Session, id_trabajador: int, *, actor: Usuario) -> TrabajadorResponse:
    return _cambiar_estado(db, id_trabajador, True, actor)


def desactivar(db: Session, id_trabajador: int, *, actor: Usuario) -> TrabajadorResponse:
    return _cambiar_estado(db, id_trabajador, False, actor)
