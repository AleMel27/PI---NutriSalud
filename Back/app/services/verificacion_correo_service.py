from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.enums import EstadoVerificacionCorreo as Estado, RolNombre
from app.models.usuario import Usuario
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import empresa_repository, trabajador_repository, usuario_repository
from app.repositories import verificacion_correo_repository as repository
from app.schemas._common import ahora_peru
from app.schemas.auditoria import AuditoriaCreateInterna
from app.schemas.verificacion_correo import (
    VerificacionCorreoSolicitud, VerificacionCorreoReenvio,
    VerificacionCorreoConfirmacion, VerificacionCorreoResponse,
)
from app.services import auditoria_service
from app.utils import correo, otp
from app.utils.autorizacion import autorizar_actor


def _cargar(db: Session, datos: VerificacionCorreoSolicitud, actor: Usuario):
    actor = autorizar_actor(db, actor, RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR)
    trabajador = trabajador_repository.buscar_por_id(db, datos.id_trabajador)
    if trabajador is None:
        raise AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")
    empresa = empresa_repository.buscar_por_id(db, trabajador.id_empresa, bloquear=True)
    trabajador = trabajador_repository.buscar_por_id(db, datos.id_trabajador, bloquear=True)
    if trabajador is None:
        raise AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")
    if empresa is None or trabajador.id_empresa != empresa.id_empresa:
        raise AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    if not empresa.activo:
        raise AppError(409, "La empresa seleccionada se encuentra desactivada", "EMPRESA_INACTIVA")
    if not trabajador.activo:
        raise AppError(409, "El trabajador se encuentra desactivado", "TRABAJADOR_INACTIVO")
    if datos.correo_destino != trabajador.correo:
        raise AppError(409, "El correo electrónico del trabajador ha cambiado", "CORREO_MODIFICADO")
    return trabajador, actor


def _auditar(db: Session, id_usuario: int | None, accion: str, entidad: str, identificador: int) -> None:
    auditoria_service.registrar(db, AuditoriaCreateInterna(
        id_usuario=id_usuario, accion=accion, entidad=entidad, id_entidad=identificador,
    ))


def _cancelar_pendientes(db: Session, id_trabajador: int, id_actor: int) -> None:
    if repository.cancelar_pendientes(db, id_trabajador):
        _auditar(db, id_actor, "CANCELAR_VERIFICACIONES", "trabajador", id_trabajador)


def _guardar(db: Session, solicitud: VerificacionCorreo, id_actor: int, accion: str) -> None:
    repository.actualizar(db, solicitud, estado=solicitud.estado, intentos=solicitud.intentos,
                          fecha_verificacion=solicitud.fecha_verificacion)
    _auditar(db, id_actor, accion, "verificacion_correo", solicitud.id_verificacion)


def _compensar(db: Session, id_verificacion: int, id_actor: int) -> None:
    try:
        actor = usuario_repository.buscar_por_id(db, id_actor, bloquear=True)
        solicitud = repository.buscar_por_id(db, id_verificacion, bloquear=True)
        if solicitud is None or solicitud.estado != Estado.PENDIENTE:
            db.rollback()
            return
        solicitud.estado = Estado.CANCELADO
        _guardar(db, solicitud, actor.id_usuario if actor is not None else None, "CANCELAR_VERIFICACION")
        db.commit()
    except Exception:
        db.rollback()
        raise


def _solicitar(db: Session, datos: VerificacionCorreoSolicitud, actor: Usuario, accion: str) -> VerificacionCorreoResponse:
    try:
        trabajador, actor = _cargar(db, datos, actor)
        if trabajador.correo_verificado:
            raise AppError(409, "El correo electrónico ya está verificado", "CORREO_YA_VERIFICADO")
        configuracion = correo.configurar_correo()
        otp.validar_configuracion_otp()
        settings = get_settings()
        ahora = ahora_peru().replace(tzinfo=None, microsecond=0)
        ultima = repository.obtener_ultima(db, trabajador.id_trabajador, bloquear=True)
        if ultima is not None and ahora < ultima.fecha_creacion + timedelta(seconds=settings.EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS):
            raise AppError(429, "Debe esperar antes de solicitar otro código", "REENVIO_PREMATURO")
        # DATETIME tiene segundos: ventana (ahora - 1 hora, ahora].
        recientes = repository.listar_ids_en_periodo(
            db, trabajador.id_trabajador, ahora - timedelta(hours=1) + timedelta(seconds=1),
            ahora + timedelta(seconds=1), settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR,
        )
        if len(recientes) >= settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR:
            raise AppError(429, "Ha alcanzado el límite de solicitudes por hora", "LIMITE_SOLICITUDES")
        _cancelar_pendientes(db, trabajador.id_trabajador, actor.id_usuario)
        codigo = otp.generar_codigo()
        solicitud = repository.registrar(db, VerificacionCorreo(
            id_trabajador=trabajador.id_trabajador, correo_destino=trabajador.correo,
            codigo_hash="0" * 64, estado=Estado.PENDIENTE, intentos=0, fecha_creacion=ahora,
            fecha_expiracion=ahora + timedelta(minutes=settings.EMAIL_VERIFICATION_EXPIRE_MINUTES),
        ))
        solicitud.codigo_hash = otp.calcular_hmac(codigo, id_trabajador=trabajador.id_trabajador,
            correo=trabajador.correo, id_verificacion=solicitud.id_verificacion)
        # El flush de auditoría persiste el HMAC definitivo antes del commit.
        _auditar(db, actor.id_usuario, accion, "verificacion_correo", solicitud.id_verificacion)
        respuesta = VerificacionCorreoResponse.model_validate(solicitud)
        id_actor = actor.id_usuario
        contenido = {"nombre": trabajador.nombres, "codigo": codigo.get_secret_value(),
                     "minutos": settings.EMAIL_VERIFICATION_EXPIRE_MINUTES}
        db.commit()
    except Exception:
        db.rollback()
        raise
    try:
        correo.enviar_correo(configuracion, respuesta.correo_destino,
                             "Verifica tu correo en NutriSalud", "verificacion_correo.html", contenido)
    except Exception:
        _compensar(db, respuesta.id_verificacion, id_actor)
        raise AppError(503, "El servicio de correo no está disponible temporalmente", "CORREO_NO_DISPONIBLE") from None
    return respuesta


def solicitar(db: Session, datos: VerificacionCorreoSolicitud, *, actor: Usuario) -> VerificacionCorreoResponse:
    return _solicitar(db, datos, actor, "SOLICITAR_VERIFICACION")


def reenviar(db: Session, datos: VerificacionCorreoReenvio, *, actor: Usuario) -> VerificacionCorreoResponse:
    return _solicitar(db, datos, actor, "REENVIAR_VERIFICACION")


def confirmar(db: Session, datos: VerificacionCorreoConfirmacion, *, actor: Usuario) -> VerificacionCorreoResponse:
    try:
        trabajador, actor = _cargar(db, datos, actor)
        otp.validar_configuracion_otp()
        settings = get_settings()
        solicitud = repository.obtener_ultima(db, trabajador.id_trabajador, bloquear=True)
        if solicitud is None:
            raise AppError(404, "No existe una solicitud de verificación", "VERIFICACION_NO_ENCONTRADA")
        if solicitud.correo_destino != trabajador.correo:
            raise AppError(409, "El correo electrónico del trabajador ha cambiado", "CORREO_MODIFICADO")
        errores = {
            Estado.VERIFICADO: (409, "El código de verificación ya fue utilizado", "CODIGO_UTILIZADO"),
            Estado.CANCELADO: (409, "El código de verificación fue cancelado", "CODIGO_CANCELADO"),
            Estado.EXPIRADO: (400, "El código de verificación ha expirado", "CODIGO_EXPIRADO"),
            Estado.BLOQUEADO: (429, "Ha alcanzado el límite de intentos permitidos", "LIMITE_INTENTOS"),
        }
        if solicitud.estado in errores:
            raise AppError(*errores[solicitud.estado])
        if trabajador.correo_verificado:
            raise AppError(409, "El correo electrónico ya está verificado", "CORREO_YA_VERIFICADO")
        ahora = ahora_peru().replace(tzinfo=None, microsecond=0)
        if ahora >= solicitud.fecha_expiracion:
            solicitud.estado = Estado.EXPIRADO
            _guardar(db, solicitud, actor.id_usuario, "EXPIRAR_VERIFICACION")
            error = AppError(400, "El código de verificación ha expirado", "CODIGO_EXPIRADO")
        elif solicitud.intentos >= settings.EMAIL_VERIFICATION_MAX_ATTEMPTS:
            solicitud.estado = Estado.BLOQUEADO
            _guardar(db, solicitud, actor.id_usuario, "BLOQUEAR_VERIFICACION")
            error = AppError(429, "Ha alcanzado el límite de intentos permitidos", "LIMITE_INTENTOS")
        elif not otp.verificar_codigo(datos.codigo, solicitud.codigo_hash, id_trabajador=trabajador.id_trabajador,
                                      correo=trabajador.correo, id_verificacion=solicitud.id_verificacion):
            solicitud.intentos += 1
            solicitud.estado = Estado.BLOQUEADO if solicitud.intentos >= settings.EMAIL_VERIFICATION_MAX_ATTEMPTS else Estado.PENDIENTE
            _guardar(db, solicitud, actor.id_usuario,
                     "BLOQUEAR_VERIFICACION" if solicitud.estado == Estado.BLOQUEADO else "INTENTAR_VERIFICACION")
            if solicitud.estado == Estado.BLOQUEADO:
                error = AppError(429, "Ha alcanzado el límite de intentos permitidos", "LIMITE_INTENTOS")
            else:
                error = AppError(400, "El código de verificación es incorrecto", "CODIGO_INCORRECTO")
        else:
            solicitud.estado, solicitud.fecha_verificacion = Estado.VERIFICADO, ahora
            trabajador.correo_verificado, trabajador.fecha_verificacion_correo = True, ahora
            _guardar(db, solicitud, actor.id_usuario, "CONFIRMAR_VERIFICACION")
            _cancelar_pendientes(db, trabajador.id_trabajador, actor.id_usuario)
            respuesta = VerificacionCorreoResponse.model_validate(solicitud)
            db.commit()
            return respuesta
        db.commit()
    except Exception:
        db.rollback()
        raise
    # Los rechazos con cambios persistentes se lanzan después del commit.
    raise error
