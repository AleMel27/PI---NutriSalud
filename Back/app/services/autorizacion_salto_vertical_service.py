from datetime import datetime

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.enums import EstadoAutorizacionSaltoVertical as Decision, RolNombre
from app.models.usuario import Usuario
from app.repositories import empresa_repository, trabajador_repository
from app.repositories import autorizacion_salto_vertical_repository as repository
from app.schemas._common import Fecha, ahora_peru
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.autorizacion_salto_vertical import (
    AutorizacionSaltoVerticalCreate, AutorizacionSaltoVerticalCreateInterno,
    AutorizacionSaltoVerticalResponse, AutorizacionSaltoVerticalHistorial,
    AutorizacionSaltoVerticalEstadoResponse, AutorizacionSaltoVerticalEstadoResumen,
    EstadoAutorizacionEfectivo as Estado,
)
from app.schemas.paginacion import PaginacionParams
from app.services import auditoria_service
from app.utils.autorizacion import autorizar_actor
from app.utils.paginacion import calcular_offset

fecha_validator = TypeAdapter(Fecha)


def _autorizar_medico(db: Session, actor: Usuario) -> Usuario:
    actor = autorizar_actor(db, actor, *RolNombre)
    if actor.rol.nombre != RolNombre.MEDICO_OCUPACIONAL:
        raise AppError(403, "Solo el personal médico autorizado puede realizar esta operación", "PERMISO_MEDICO_REQUERIDO")
    return actor


def _trabajador(db: Session, id_trabajador: int, *, exigir_activo: bool = False):
    trabajador = trabajador_repository.buscar_por_id(db, id_trabajador)
    if trabajador is None:
        raise AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")
    empresa = empresa_repository.buscar_por_id(db, trabajador.id_empresa, bloquear=True)
    trabajador = trabajador_repository.buscar_por_id(db, id_trabajador, bloquear=True)
    if trabajador is None:
        raise AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")
    if empresa is None:
        raise AppError(404, "La empresa seleccionada no existe", "EMPRESA_NO_ENCONTRADA")
    if trabajador.id_empresa != empresa.id_empresa:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    if exigir_activo:
        if not empresa.activo:
            raise AppError(409, "La empresa del trabajador se encuentra desactivada", "EMPRESA_INACTIVA")
        if not trabajador.activo:
            raise AppError(409, "El trabajador se encuentra desactivado", "TRABAJADOR_INACTIVO")
    return trabajador


def _estado_efectivo(decision: AutorizacionSaltoVertical | None, instante: datetime) -> Estado:
    if decision is None:
        return Estado.PENDIENTE
    if decision.estado == Decision.NO_AUTORIZADO:
        return Estado.NO_AUTORIZADO
    if decision.fecha_vencimiento is not None and instante >= decision.fecha_vencimiento:
        return Estado.VENCIDO
    return Estado.AUTORIZADO


def _exigir_autorizada(decision: AutorizacionSaltoVertical | None, instante: datetime) -> None:
    estado = _estado_efectivo(decision, instante)
    if estado == Estado.PENDIENTE:
        raise AppError(409, "El trabajador no cuenta con autorización médica", "AUTORIZACION_PENDIENTE")
    if estado == Estado.NO_AUTORIZADO:
        raise AppError(409, "El trabajador no está autorizado para realizar el salto vertical", "SALTO_NO_AUTORIZADO")
    if estado == Estado.VENCIDO:
        raise AppError(409, "La autorización médica ha vencido", "AUTORIZACION_VENCIDA")


def registrar(db: Session, datos: AutorizacionSaltoVerticalCreate, *, actor: Usuario) -> AutorizacionSaltoVerticalResponse:
    try:
        actor = _autorizar_medico(db, actor)
        _trabajador(db, datos.id_trabajador, exigir_activo=True)
        ahora = ahora_peru().replace(tzinfo=None, microsecond=0)
        try:
            interno = AutorizacionSaltoVerticalCreateInterno(
                **datos.model_dump(), id_medico=actor.id_usuario, fecha_decision=ahora,
            )
        except ValidationError:
            raise AppError(422, "Los datos de la solicitud no son válidos", "ERROR_VALIDACION") from None
        if interno.estado == Decision.AUTORIZADO:
            if interno.fecha_vencimiento is None:
                raise AppError(422, "La autorización requiere fecha de vencimiento", "ERROR_VALIDACION")
            # El trabajador y su empresa ya están bloqueados por _trabajador.
            # Lectura bloqueante: dos solicitudes concurrentes no pueden renovar a la vez.
            anterior = repository.obtener_ultima(
                db, datos.id_trabajador, hasta=ahora, bloquear=True, incluir_observacion=False,
            )
            if _estado_efectivo(anterior, ahora) == Estado.AUTORIZADO:
                raise AppError(409, "Ya existe una autorización vigente", "AUTORIZACION_VIGENTE")
        # NO_AUTORIZADO sigue disponible para una revocación médica justificada.
        decision = repository.registrar(db, AutorizacionSaltoVertical(**interno.model_dump()))
        auditoria_service.registrar(db, AuditoriaCreateInterna(
            id_usuario=actor.id_usuario, accion="REGISTRAR_DECISION", entidad="autorizacion_salto_vertical",
            id_entidad=decision.id_autorizacion, detalle={"estado": decision.estado.value},
        ))
        respuesta = AutorizacionSaltoVerticalResponse.model_validate(decision)
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise


def consultar_estado(db: Session, id_trabajador: int, *, actor: Usuario,
                     hasta: datetime | None = None) -> AutorizacionSaltoVerticalEstadoResponse | AutorizacionSaltoVerticalEstadoResumen:
    try:
        actor = autorizar_actor(db, actor, *RolNombre)
        _trabajador(db, id_trabajador)
        try:
            instante = fecha_validator.validate_python(hasta) if hasta is not None else ahora_peru().replace(tzinfo=None, microsecond=0)
        except ValidationError:
            raise AppError(422, "Los datos de la solicitud no son válidos", "ERROR_VALIDACION") from None
        medico = actor.rol.nombre == RolNombre.MEDICO_OCUPACIONAL
        decision = repository.obtener_ultima(db, id_trabajador, hasta=instante, bloquear=True, incluir_observacion=medico)
        estado = _estado_efectivo(decision, instante)
        if medico:
            respuesta = AutorizacionSaltoVerticalEstadoResponse(
                id_trabajador=id_trabajador, estado=estado,
                ultima_decision=AutorizacionSaltoVerticalResponse.model_validate(decision) if decision is not None else None,
            )
        else:
            respuesta = AutorizacionSaltoVerticalEstadoResumen(id_trabajador=id_trabajador, estado=estado)
        db.rollback()
        return respuesta
    except Exception:
        db.rollback()
        raise


def historial(db: Session, id_trabajador: int, params: PaginacionParams, *, actor: Usuario) -> AutorizacionSaltoVerticalHistorial:
    try:
        _autorizar_medico(db, actor)
        _trabajador(db, id_trabajador)
        decisiones = repository.listar_historial(db, id_trabajador, offset=calcular_offset(params), limit=params.size, bloquear=True)
        respuesta = AutorizacionSaltoVerticalHistorial(
            id_trabajador=id_trabajador,
            autorizaciones=[AutorizacionSaltoVerticalResponse.model_validate(d) for d in decisiones],
        )
        db.rollback()
        return respuesta
    except Exception:
        db.rollback()
        raise


def exigir_vigente(db: Session, id_trabajador: int, fecha_evaluacion: datetime, *, actor: Usuario) -> AutorizacionSaltoVertical:
    """El invocante conserva la transacción y los locks, incluso ante un rechazo."""
    autorizar_actor(db, actor, RolNombre.MEDICO_OCUPACIONAL, RolNombre.EVALUADOR)
    _trabajador(db, id_trabajador, exigir_activo=True)
    ahora = ahora_peru().replace(tzinfo=None, microsecond=0)
    try:
        instante = fecha_validator.validate_python(fecha_evaluacion)
    except ValidationError:
        raise AppError(422, "Los datos de la solicitud no son válidos", "ERROR_VALIDACION") from None
    actual = repository.obtener_ultima(db, id_trabajador, hasta=ahora, bloquear=True, incluir_observacion=False)
    _exigir_autorizada(actual, ahora)
    aplicable = actual if instante == ahora else repository.obtener_ultima(
        db, id_trabajador, hasta=instante, bloquear=True, incluir_observacion=False,
    )
    _exigir_autorizada(aplicable, instante)
    if actual.id_trabajador != id_trabajador or aplicable.id_trabajador != id_trabajador:
        raise AppError(409, "No existe una autorización médica vigente para realizar el salto", "AUTORIZACION_NO_VIGENTE")
    return aplicable
