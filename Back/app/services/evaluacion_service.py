from datetime import datetime

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import RolNombre, EstadoNotificacion, TipoNotificacion, TipoEvaluacionCodigo
from app.models.evaluacion import Evaluacion
from app.models.notificacion_correo import NotificacionCorreo
from app.models.usuario import Usuario
from app.repositories import empresa_repository, trabajador_repository, tipo_evaluacion_repository
from app.repositories import evaluacion_repository as repository, notificacion_correo_repository
from app.schemas._common import ahora_peru
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.evaluacion import EvaluacionResponse
from app.schemas.filtros import EvaluacionFiltros
from app.schemas.paginacion import PaginacionParams, RespuestaPaginada
from app.services import auditoria_service
from app.utils.autorizacion import autorizar_actor
from app.utils.paginacion import calcular_offset, construir_paginacion

ROLES_CLINICOS = (RolNombre.MEDICO_OCUPACIONAL, RolNombre.EVALUADOR)


def _bloquear_trabajador(db: Session, id_trabajador: int):
    trabajador = trabajador_repository.buscar_por_id(db, id_trabajador)
    if trabajador is None:
        raise AppError(404, 'El trabajador no fue encontrado', 'TRABAJADOR_NO_ENCONTRADO')
    empresa = empresa_repository.buscar_por_id(db, trabajador.id_empresa, bloquear=True)
    trabajador = trabajador_repository.buscar_por_id(db, id_trabajador, bloquear=True)
    if trabajador is None:
        raise AppError(404, 'El trabajador no fue encontrado', 'TRABAJADOR_NO_ENCONTRADO')
    if empresa is None:
        raise AppError(404, 'La empresa seleccionada no existe', 'EMPRESA_NO_ENCONTRADA')
    if trabajador.id_empresa != empresa.id_empresa:
        raise AppError(403, 'No tiene permisos para realizar esta operación', 'ACCESO_DENEGADO')
    if not empresa.activo:
        raise AppError(409, 'La empresa del trabajador se encuentra desactivada', 'EMPRESA_INACTIVA')
    if not trabajador.activo:
        raise AppError(409, 'El trabajador se encuentra desactivado', 'TRABAJADOR_INACTIVO')
    return trabajador


def _validar_registro(trabajador, fecha: datetime) -> None:
    if not trabajador.correo_verificado:
        raise AppError(400, 'El trabajador debe verificar su correo electrónico', 'CORREO_NO_VERIFICADO')
    nacimiento, dia = trabajador.fecha_nacimiento, fecha.date()
    edad = dia.year - nacimiento.year - ((dia.month, dia.day) < (nacimiento.month, nacimiento.day))
    ahora = ahora_peru().replace(tzinfo=None, microsecond=0)
    if fecha > ahora or edad < 18:
        raise AppError(422, 'Los datos de la solicitud no son válidos', 'ERROR_VALIDACION')


def resolver_tipo(db: Session, codigo: TipoEvaluacionCodigo):
    tipo = tipo_evaluacion_repository.buscar_por_codigo(db, codigo)
    if tipo is None or tipo.codigo != codigo:
        raise AppError(500, 'Ocurrió un error interno. Inténtelo más tarde', 'ERROR_INTERNO')
    return tipo


def _obtener(db: Session, id_evaluacion: int, *, bloquear=False, incluir_observaciones=True) -> Evaluacion:
    cabecera = repository.buscar_por_id(db, id_evaluacion, bloquear=bloquear, incluir_observaciones=incluir_observaciones)
    if cabecera is None:
        raise AppError(404, 'La evaluación no fue encontrada', 'EVALUACION_NO_ENCONTRADA')
    return cabecera


def _propiedad(cabecera: Evaluacion, actor: Usuario, *, corregir: bool = False) -> None:
    if actor.rol.nombre == RolNombre.EVALUADOR and cabecera.id_usuario_registro != actor.id_usuario:
        if corregir:
            raise AppError(403, 'No tiene permisos para corregir esta evaluación', 'EVALUACION_AJENA')
        raise AppError(403, 'No tiene permisos para realizar esta operación', 'ACCESO_DENEGADO')


def _respuesta_cabecera(cabecera: Evaluacion, actor: Usuario) -> EvaluacionResponse:
    return EvaluacionResponse(
        id_evaluacion=cabecera.id_evaluacion, id_trabajador=cabecera.id_trabajador,
        id_tipo_evaluacion=cabecera.id_tipo_evaluacion, id_usuario_registro=cabecera.id_usuario_registro,
        fecha_evaluacion=cabecera.fecha_evaluacion, fecha_registro=cabecera.fecha_registro,
        observaciones=cabecera.observaciones if actor.rol.nombre == RolNombre.MEDICO_OCUPACIONAL else None,
    )


def _eventos(db: Session, cabecera: Evaluacion, trabajador, actor: Usuario, *, correccion: dict | None = None,
             tipo_notificacion: TipoNotificacion = TipoNotificacion.RESULTADO, canceladas: int = 0) -> None:
    if correccion is not None:
        correccion["notificaciones_canceladas"] = canceladas
    auditoria_service.registrar(db, AuditoriaCreateInterna(
        id_usuario=actor.id_usuario, accion='REGISTRAR_EVALUACION' if correccion is None else 'CORREGIR_EVALUACION',
        entidad='evaluacion', id_entidad=cabecera.id_evaluacion, detalle=correccion,
    ))
    notificacion_correo_repository.registrar(db, NotificacionCorreo(
        id_evaluacion=cabecera.id_evaluacion, correo_destino=trabajador.correo,
        asunto='Resultados de evaluación NutriSalud' if tipo_notificacion == TipoNotificacion.RESULTADO else 'Actualización de evaluación NutriSalud',
        tipo=tipo_notificacion,
        estado=EstadoNotificacion.PENDIENTE, intentos=0, fecha_envio=None, mensaje_error=None,
    ))


def _cambios_auditables(antes: dict, despues: dict, motivo: str) -> dict:
    cambios = {}
    for campo, valor in antes.items():
        if valor != despues[campo]:
            if campo == 'observaciones':
                cambios[campo] = {'modificada': True}
            else:
                cambios[campo] = {'antes': str(valor), 'despues': str(despues[campo])}
    return {'motivo_correccion': motivo, 'cambios': cambios}


def buscar_por_id(db: Session, id_evaluacion: int, *, actor: Usuario) -> EvaluacionResponse:
    try:
        actor = autorizar_actor(db, actor, *ROLES_CLINICOS)
        cabecera = _obtener(db, id_evaluacion, incluir_observaciones=actor.rol.nombre == RolNombre.MEDICO_OCUPACIONAL)
        _propiedad(cabecera, actor)
        respuesta = _respuesta_cabecera(cabecera, actor)
        db.rollback()
        return respuesta
    except Exception:
        db.rollback()
        raise


def listar(db: Session, filtros: EvaluacionFiltros, params: PaginacionParams, *, actor: Usuario) -> RespuestaPaginada[EvaluacionResponse]:
    try:
        actor = autorizar_actor(db, actor, *ROLES_CLINICOS)
        criterios = filtros.model_dump(exclude_none=True)
        medico = actor.rol.nombre == RolNombre.MEDICO_OCUPACIONAL
        if not medico:
            criterios['id_usuario_registro'] = actor.id_usuario
        registros = repository.listar(db, **criterios, offset=calcular_offset(params), limit=params.size, incluir_observaciones=medico)
        total = repository.contar(db, **criterios)
        respuesta = construir_paginacion([_respuesta_cabecera(c, actor) for c in registros], total, params)
        db.rollback()
        return respuesta
    except Exception:
        db.rollback()
        raise


def historial(db: Session, id_trabajador: int, params: PaginacionParams, *, actor: Usuario) -> RespuestaPaginada[EvaluacionResponse]:
    return listar(db, EvaluacionFiltros(id_trabajador=id_trabajador), params, actor=actor)
