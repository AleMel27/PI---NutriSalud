from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.empresa import Empresa
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.repositories import empresa_repository
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.empresa import EmpresaCreate, EmpresaResponse, EmpresaUpdate
from app.schemas.filtros import EmpresaFiltros
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.services import auditoria_service
from app.utils.autorizacion import autorizar_actor
from app.utils.integridad import es_duplicado
from app.utils.paginacion import calcular_offset, construir_paginacion


def _obtener(db: Session, id_empresa: int, *, bloquear: bool = False) -> Empresa:
    empresa = empresa_repository.buscar_por_id(db, id_empresa, bloquear=bloquear)
    if empresa is None:
        raise AppError(404, "La empresa no fue encontrada", "EMPRESA_NO_ENCONTRADA")
    return empresa


def _confirmar(db: Session, empresa: Empresa, actor: Usuario, accion: str, campos: list[str]) -> EmpresaResponse:
    auditoria_service.registrar(db, AuditoriaCreateInterna(
        id_usuario=actor.id_usuario, accion=accion, entidad="empresa",
        id_entidad=empresa.id_empresa, detalle={"campos": campos},
    ))
    respuesta = EmpresaResponse.model_validate(empresa)
    db.commit()
    return respuesta


def buscar_por_id(db: Session, id_empresa: int) -> EmpresaResponse:
    return EmpresaResponse.model_validate(_obtener(db, id_empresa))


def buscar_por_ruc(db: Session, ruc: str) -> EmpresaResponse:
    empresa = empresa_repository.buscar_por_ruc(db, ruc)
    if empresa is None:
        raise AppError(404, "La empresa no fue encontrada", "EMPRESA_NO_ENCONTRADA")
    return EmpresaResponse.model_validate(empresa)


def listar(db: Session, filtros: EmpresaFiltros, params: PaginacionParams) -> RespuestaPaginada[EmpresaResponse]:
    criterios = filtros.model_dump(exclude_none=True)
    registros = empresa_repository.listar(db, **criterios, offset=calcular_offset(params), limit=params.size)
    total = empresa_repository.contar(db, **criterios)
    return construir_paginacion([EmpresaResponse.model_validate(e) for e in registros], total, params)


def registrar(db: Session, datos: EmpresaCreate, *, actor: Usuario) -> EmpresaResponse:
    try:
        actor = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR)
        if empresa_repository.buscar_por_ruc(db, datos.ruc) is not None:
            raise AppError(409, "El RUC ya está registrado", "RUC_DUPLICADO")
        empresa = empresa_repository.registrar(db, Empresa(**datos.model_dump()))
        return _confirmar(db, empresa, actor, "REGISTRAR", list(datos.model_dump()))
    except IntegrityError as error:
        db.rollback()
        if es_duplicado(error, "uq_empresa_ruc"):
            raise AppError(409, "El RUC ya está registrado", "RUC_DUPLICADO") from None
        raise
    except Exception:
        db.rollback()
        raise


def actualizar(db: Session, id_empresa: int, datos: EmpresaUpdate, *, actor: Usuario) -> EmpresaResponse:
    try:
        actor = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR)
        empresa = _obtener(db, id_empresa, bloquear=True)
        cambios = {campo: valor for campo, valor in datos.model_dump(exclude_unset=True).items()
                   if valor != getattr(empresa, campo)}
        if not cambios:
            respuesta = EmpresaResponse.model_validate(empresa)
            db.rollback()
            return respuesta
        if "ruc" in cambios:
            duplicada = empresa_repository.buscar_por_ruc(db, datos.ruc)
            if duplicada is not None and duplicada.id_empresa != id_empresa:
                raise AppError(409, "El RUC ya está registrado", "RUC_DUPLICADO")
        empresa.ruc = cambios.get("ruc", empresa.ruc)
        empresa.razon_social = cambios.get("razon_social", empresa.razon_social)
        empresa.nombre_contacto = cambios.get("nombre_contacto", empresa.nombre_contacto)
        empresa.correo_contacto = cambios.get("correo_contacto", empresa.correo_contacto)
        empresa.telefono = cambios.get("telefono", empresa.telefono)
        empresa.direccion = cambios.get("direccion", empresa.direccion)
        empresa.activo = cambios.get("activo", empresa.activo)
        empresa_repository.actualizar(db, empresa)
        return _confirmar(db, empresa, actor, "ACTUALIZAR", list(cambios))
    except IntegrityError as error:
        db.rollback()
        if es_duplicado(error, "uq_empresa_ruc"):
            raise AppError(409, "El RUC ya está registrado", "RUC_DUPLICADO") from None
        raise
    except Exception:
        db.rollback()
        raise


def _cambiar_estado(db: Session, id_empresa: int, activo: bool, actor: Usuario) -> EmpresaResponse:
    try:
        actor = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR)
        empresa = _obtener(db, id_empresa, bloquear=True)
        if empresa.activo == activo:
            if activo:
                raise AppError(409, "La empresa ya se encuentra activa", "EMPRESA_YA_ACTIVA")
            raise AppError(409, "La empresa se encuentra desactivada", "EMPRESA_INACTIVA")
        empresa.activo = activo
        empresa_repository.actualizar(db, empresa)
        return _confirmar(db, empresa, actor, "ACTIVAR" if activo else "DESACTIVAR", ["activo"])
    except Exception:
        db.rollback()
        raise


def activar(db: Session, id_empresa: int, *, actor: Usuario) -> EmpresaResponse:
    return _cambiar_estado(db, id_empresa, True, actor)


def desactivar(db: Session, id_empresa: int, *, actor: Usuario) -> EmpresaResponse:
    return _cambiar_estado(db, id_empresa, False, actor)
