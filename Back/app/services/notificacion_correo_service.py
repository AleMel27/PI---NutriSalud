"""Operaciones internas de persistencia, sin worker automático. Cada comando confirma su unidad."""
from datetime import timedelta
import asyncio
import secrets

from pydantic import SecretStr, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.enums import EstadoNotificacion, RolNombre, TipoErrorNotificacion, TipoEvaluacionCodigo, TipoNotificacion
from app.models.usuario import Usuario
from app.repositories import (empresa_repository, trabajador_repository, evaluacion_repository,
    evaluacion_imc_repository, evaluacion_salto_vertical_repository, tipo_evaluacion_repository)
from app.repositories import notificacion_correo_repository as repository
from app.schemas._common import ahora_peru
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.evaluacion import EvaluacionResponse
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalResponse
from app.schemas.notificacion_correo import NotificacionCorreoResponse, NotificacionCorreoEstadoInterno, NotificacionReservaInterna
from app.schemas.paginacion import PaginacionParams
from app.services import auditoria_service
from app.utils.autorizacion import autorizar_actor
from app.utils.correo_resultados import ResultadoSMTP, enviar_resultado
from app.utils.exclusion_notificaciones import GuardiaNotificaciones, exigir_guardia


MENSAJES = {
    TipoErrorNotificacion.RECUPERABLE: 'El transporte informó un fallo recuperable',
    TipoErrorNotificacion.PERMANENTE: 'El transporte informó un fallo permanente',
    TipoErrorNotificacion.INCIERTO: 'No se pudo confirmar el resultado del envío',
}


def _autorizar(db, actor):
    # Sin actor: proceso automático confiable, nunca entrada desde HTTP.
    if actor is not None:
        return autorizar_actor(db, actor, RolNombre.MEDICO_OCUPACIONAL)
    return None


def _ahora():
    return ahora_peru().replace(tzinfo=None, microsecond=0)


def _conflicto():
    return AppError(409, 'La notificación no dispone de una reserva vigente', 'RESERVA_NO_VIGENTE')


def _bloquear(db: Session, identificador: int):
    ruta = repository.buscar_contexto(db, identificador)
    if ruta is None:
        raise AppError(404, 'La notificación no fue encontrada', 'NOTIFICACION_NO_ENCONTRADA')
    id_evaluacion, id_trabajador, id_empresa = ruta
    empresa = empresa_repository.buscar_por_id(db, id_empresa, bloquear=True)
    trabajador = trabajador_repository.buscar_por_id(db, id_trabajador, bloquear=True)
    cabecera = evaluacion_repository.buscar_por_id(db, id_evaluacion, bloquear=True, incluir_observaciones=False)
    notificacion = repository.buscar_por_id(db, identificador, bloquear=True)
    if (empresa is None or trabajador is None or cabecera is None or notificacion is None
        or trabajador.id_empresa != id_empresa or cabecera.id_trabajador != id_trabajador
        or notificacion.id_evaluacion != id_evaluacion):
        raise _conflicto()
    return empresa, trabajador, cabecera, notificacion


def _auditar(db, actor, notificacion, accion, estado, tipo_error=None):
    auditoria_service.registrar(db, AuditoriaCreateInterna(id_usuario=actor.id_usuario if actor is not None else None,
        accion=accion, entidad='notificacion_correo', id_entidad=notificacion.id_notificacion,
        detalle={'estado': estado, 'tipo_error': tipo_error, 'intentos': notificacion.intentos,
                 'origen': 'AUTOMATICO' if actor is None else 'INTERNO_MEDICO'}))


def _resultado(db, cabecera):
    tipo = tipo_evaluacion_repository.buscar_por_id(db, cabecera.id_tipo_evaluacion)
    cab = EvaluacionResponse(id_evaluacion=cabecera.id_evaluacion, id_trabajador=cabecera.id_trabajador,
        id_tipo_evaluacion=cabecera.id_tipo_evaluacion, id_usuario_registro=cabecera.id_usuario_registro,
        fecha_evaluacion=cabecera.fecha_evaluacion, fecha_registro=cabecera.fecha_registro, observaciones=None)
    if tipo is not None and tipo.codigo == TipoEvaluacionCodigo.IMC:
        d = evaluacion_imc_repository.buscar_por_evaluacion(db, cabecera.id_evaluacion, bloquear=True, incluir_observaciones=False)
        if d is not None:
            return EvaluacionIMCResponse(id_evaluacion=d.id_evaluacion, evaluacion=cab, peso_kg=d.peso_kg,
                talla_m=d.talla_m, imc=d.imc, id_clasificacion=d.id_clasificacion, clasificacion=d.clasificacion)
    elif tipo is not None and tipo.codigo == TipoEvaluacionCodigo.SALTO_VERTICAL:
        d = evaluacion_salto_vertical_repository.buscar_por_evaluacion(db, cabecera.id_evaluacion, bloquear=True, incluir_observaciones=False)
        if d is not None:
            return EvaluacionSaltoVerticalResponse(id_evaluacion=d.id_evaluacion, evaluacion=cab,
                id_autorizacion=d.id_autorizacion, peso_kg=d.peso_kg, alcance_pie_cm=d.alcance_pie_cm,
                alcance_salto_cm=d.alcance_salto_cm, altura_salto_cm=d.altura_salto_cm, potencia_pico_w=d.potencia_pico_w)
    raise AppError(409, 'La evaluación no dispone de un resultado válido', 'RESULTADO_NO_DISPONIBLE')


def listar_disponibles(db: Session, params: PaginacionParams, *, actor: Usuario | None = None) -> list[NotificacionCorreoResponse]:
    try:
        _autorizar(db, actor)
        config = get_settings()
        filas = repository.listar_disponibles(db, hasta=_ahora()-timedelta(seconds=config.MAIL_RETRY_INTERVAL_SECONDS),
            max_intentos=config.MAIL_MAX_RETRIES, limit=params.size, bloquear=True)
        salida = [NotificacionCorreoResponse.model_validate(n) for n in filas]
        db.rollback()
        return salida
    except Exception:
        db.rollback()
        raise


def reservar(db: Session, id_notificacion: int, *, actor: Usuario | None = None) -> NotificacionReservaInterna:
    try:
        guardia = exigir_guardia()
        actor = _autorizar(db, actor)
        empresa, trabajador, cabecera, n = _bloquear(db, id_notificacion)
        if not empresa.activo or not trabajador.activo:
            raise AppError(409, 'La empresa o trabajador no se encuentra activo', 'DESTINATARIO_INACTIVO')
        if not trabajador.correo_verificado or trabajador.correo != n.correo_destino:
            raise AppError(409, 'El destinatario actual no está verificado', 'DESTINATARIO_NO_VIGENTE')
        resultado = _resultado(db, cabecera)
        config, ahora, token = get_settings(), _ahora(), secrets.token_hex(16)
        if repository.reservar(db, id_notificacion, reserva_token=token, fecha_intento=ahora,
            reintentar_hasta=ahora-timedelta(seconds=config.MAIL_RETRY_INTERVAL_SECONDS), max_intentos=config.MAIL_MAX_RETRIES) != 1:
            raise _conflicto()
        n = repository.buscar_por_id(db, id_notificacion, bloquear=True)
        salida = NotificacionReservaInterna(id_notificacion=n.id_notificacion, tipo=n.tipo, asunto=n.asunto,
            fecha_ultimo_intento=n.fecha_ultimo_intento, reserva_token=SecretStr(token), correo_destino=n.correo_destino,
            nombre_trabajador=f'{trabajador.nombres} {trabajador.apellidos}', resultado=resultado)
        _auditar(db, actor, n, 'RESERVAR_NOTIFICACION', EstadoNotificacion.PROCESANDO)
        db.commit()
        guardia.vincular_reserva(salida)
        return salida
    except Exception:
        db.rollback()
        raise


def _finalizar(db, identificador, token, actor, tipo_error):
    try:
        guardia = exigir_guardia()
        actor = _autorizar(db, actor)
        _, _, _, n = _bloquear(db, identificador)
        if n.estado != EstadoNotificacion.PROCESANDO:
            raise _conflicto()
        try:
            datos = NotificacionCorreoEstadoInterno(estado=n.estado, intentos=n.intentos,
                fecha_ultimo_intento=n.fecha_ultimo_intento, reserva_token=token)
        except ValidationError:
            raise _conflicto() from None
        if not secrets.compare_digest(datos.reserva_token.get_secret_value(), n.reserva_token):
            raise _conflicto()
        ahora = _ahora()
        corte = ahora-timedelta(seconds=get_settings().MAIL_RESERVATION_TIMEOUT_SECONDS)
        estado = EstadoNotificacion.ENVIADO if tipo_error is None else EstadoNotificacion.ERROR
        mensaje = None if tipo_error is None else MENSAJES[tipo_error]
        if repository.actualizar_reserva(db, identificador, reserva_token=n.reserva_token, vigente_desde=corte,
            estado=estado, fecha_envio=ahora if tipo_error is None else None, mensaje_error=mensaje, tipo_error=tipo_error) != 1:
            raise _conflicto()
        n = repository.buscar_por_id(db, identificador, bloquear=True)
        _auditar(db, actor, n, 'NOTIFICACION_ENVIADA' if tipo_error is None else 'NOTIFICACION_ERROR', estado, tipo_error)
        salida = NotificacionCorreoResponse.model_validate(n)
        db.commit()
        guardia.invalidar_reserva()
        return salida
    except Exception:
        db.rollback()
        raise


def confirmar_envio(db: Session, id_notificacion: int, token: SecretStr, *, actor: Usuario | None = None) -> NotificacionCorreoResponse:
    return _finalizar(db, id_notificacion, token, actor, None)


def registrar_fallo(db: Session, id_notificacion: int, token: SecretStr,
                    tipo_error: TipoErrorNotificacion, *, actor: Usuario | None = None) -> NotificacionCorreoResponse:
    try:
        tipo_error = TipoErrorNotificacion(tipo_error)
    except (ValueError, TypeError):
        db.rollback()
        raise AppError(422, 'Clasificación de fallo no válida', 'ERROR_VALIDACION') from None
    return _finalizar(db, id_notificacion, token, actor, tipo_error)


def registrar_resultado_smtp(db: Session, id_notificacion: int, token: SecretStr,
                            resultado: ResultadoSMTP) -> NotificacionCorreoResponse:
    """Frontera automática tras finalizar transporte, sin Session durante SMTP."""
    try:
        resultado = ResultadoSMTP(resultado)
    except (ValueError, TypeError):
        db.rollback()
        raise AppError(422, 'Resultado de transporte no válido', 'ERROR_VALIDACION') from None
    if resultado == ResultadoSMTP.ACEPTADO:
        return confirmar_envio(db, id_notificacion, token)
    return registrar_fallo(db, id_notificacion, token, TipoErrorNotificacion(resultado.value))


def listar_vencidas(db: Session, params: PaginacionParams, *, actor: Usuario | None = None) -> list[NotificacionCorreoResponse]:
    try:
        _autorizar(db, actor)
        corte = _ahora()-timedelta(seconds=get_settings().MAIL_RESERVATION_TIMEOUT_SECONDS)
        filas = repository.listar_reservas_vencidas(db, corte, limit=params.size, bloquear=True)
        salida = [NotificacionCorreoResponse.model_validate(n) for n in filas]
        db.rollback()
        return salida
    except Exception:
        db.rollback()
        raise


def recuperar(db: Session, id_notificacion: int, *, actor: Usuario | None = None) -> NotificacionCorreoResponse:
    """Exige exclusión del caller, adquirida antes de abrir la unidad MySQL."""
    try:
        guardia = exigir_guardia()
        actor = _autorizar(db, actor)
        _, _, _, n = _bloquear(db, id_notificacion)
        corte = _ahora()-timedelta(seconds=get_settings().MAIL_RESERVATION_TIMEOUT_SECONDS)
        if n.estado != EstadoNotificacion.PROCESANDO or repository.marcar_interrumpida(db, id_notificacion,
            reserva_token=n.reserva_token, hasta=corte, mensaje_error=MENSAJES[TipoErrorNotificacion.INCIERTO]) != 1:
            raise _conflicto()
        n = repository.buscar_por_id(db, id_notificacion, bloquear=True)
        _auditar(db, actor, n, 'RECUPERAR_NOTIFICACION', n.estado, n.tipo_error)
        salida = NotificacionCorreoResponse.model_validate(n)
        db.commit()
        guardia.invalidar_reserva()
        return salida
    except Exception:
        db.rollback()
        raise


def procesar_una(sesiones, id_notificacion: int) -> NotificacionCorreoResponse:
    """Una emisión síncrona; fábrica Session nativa, sin bucle automático.

    asyncio.run espera/cancela tareas y cierra executor antes de devolver control.
    Fallo de MySQL tras SMTP deja PROCESANDO; no repetir el transporte.
    """
    with GuardiaNotificaciones():
        if not get_settings().MAIL_ENABLED:
            raise AppError(503, 'El servicio de correo no está disponible temporalmente', 'CORREO_NO_DISPONIBLE')
        with sesiones() as db:
            reserva = reservar(db, id_notificacion)
        try:
            resultado = asyncio.run(enviar_resultado(reserva))
        except BaseException:
            # asyncio.run ya terminó el transporte; no liberar antes del intento DB.
            with sesiones() as db:
                registrar_fallo(db, id_notificacion, reserva.reserva_token, TipoErrorNotificacion.INCIERTO)
            raise
        with sesiones() as db:
            return registrar_resultado_smtp(db, id_notificacion, reserva.reserva_token, resultado)


def recuperar_segura(sesiones, id_notificacion: int) -> NotificacionCorreoResponse:
    with GuardiaNotificaciones():
        with sesiones() as db:
            return recuperar(db, id_notificacion)


def exigir_sin_procesamiento(db: Session, *, id_evaluacion=None, id_trabajador=None) -> None:
    """Caller ya bloqueó trabajador/evaluación; no controla transacción."""
    if repository.existe_procesando(db, id_evaluacion=id_evaluacion, id_trabajador=id_trabajador):
        raise AppError(409, 'Hay un envío activo; intente nuevamente más tarde', 'ENVIO_EN_PROCESO')


def preparar_correccion(db: Session, id_evaluacion: int) -> tuple[TipoNotificacion, int]:
    """Parte de la transacción clínica; no confirma ni revierte por separado."""
    exigir_sin_procesamiento(db, id_evaluacion=id_evaluacion)
    tipo = TipoNotificacion.CORRECCION if repository.existe_envio_o_incierto(db, id_evaluacion) else TipoNotificacion.RESULTADO
    total = 0
    while filas := repository.listar_cancelables(db, id_evaluacion, limit=100, bloquear=True):
        afectadas = repository.cancelar(db, [n.id_notificacion for n in filas], id_evaluacion=id_evaluacion)
        if afectadas != len(filas):
            raise _conflicto()
        total += afectadas
    return tipo, total


def cancelar_por_cambio_correo(db: Session, id_trabajador: int, correo: str) -> int:
    """Caller conserva locks de empresa/trabajador y auditoría del cambio."""
    exigir_sin_procesamiento(db, id_trabajador=id_trabajador)
    total = 0
    while ids := repository.listar_cancelables_destino(db, id_trabajador, correo):
        afectadas = repository.cancelar_destino(db, ids, id_trabajador=id_trabajador, correo=correo)
        if afectadas != len(ids):
            raise _conflicto()
        total += afectadas
    return total
