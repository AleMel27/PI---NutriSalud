"""Un envío interno por llamada; sin MySQL, reintentos ni tareas de envío separadas."""
import asyncio
from datetime import datetime, timedelta
from enum import StrEnum
from ssl import SSLCertVerificationError

from aiosmtplib import SMTP
from aiosmtplib.errors import SMTPNotSupported, SMTPResponseException
from fastapi_mail import FastMail, MessageSchema, MessageType

from app.core.config import get_settings
from app.models.enums import TipoNotificacion
from app.schemas._common import ahora_peru
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalResponse
from app.utils.correo import configurar_correo
from app.utils.exclusion_notificaciones import exigir_guardia, exigir_transporte


class ResultadoSMTP(StrEnum):
    ACEPTADO = 'ACEPTADO'
    RECUPERABLE = 'RECUPERABLE'
    PERMANENTE = 'PERMANENTE'
    INCIERTO = 'INCIERTO'


MARGEN_FINALIZACION_SECONDS = 5


async def preparar_resultado(configuracion, destinatario: str, nombre: str,
                            resultado: EvaluacionIMCResponse | EvaluacionSaltoVerticalResponse,
                            tipo: TipoNotificacion):
    """Proyección explícita: nunca entregar entidades completas a Jinja2."""
    tipo = TipoNotificacion(tipo)
    datos = {'nombre': nombre, 'fecha': resultado.evaluacion.fecha_evaluacion.strftime('%d/%m/%Y %H:%M'),
             'peso': f'{resultado.peso_kg:.2f}'}
    if isinstance(resultado, EvaluacionIMCResponse):
        dominio = 'imc'
        datos.update(talla=f'{resultado.talla_m:.2f}', imc=f'{resultado.imc:.2f}',
                     clasificacion=resultado.clasificacion.nombre)
    else:
        dominio = 'salto_vertical'
        datos.update(alcance_pie=f'{resultado.alcance_pie_cm:.1f}', alcance_salto=f'{resultado.alcance_salto_cm:.1f}',
                     altura=f'{resultado.altura_salto_cm:.1f}', potencia=f'{resultado.potencia_pico_w:.2f}')
    actualizacion = tipo == TipoNotificacion.CORRECCION
    prefijo = 'correccion' if actualizacion else 'resultado'
    asunto = 'Actualización de evaluación NutriSalud' if actualizacion else 'Resultados de evaluación NutriSalud'
    mensaje = MessageSchema(subject=asunto, recipients=[destinatario], subtype=MessageType.html, template_body=datos)
    return await FastMail(configuracion).get_message(mensaje, f'{prefijo}_{dominio}.html')


def _clasificar(error: Exception, data_iniciado: bool) -> ResultadoSMTP:
    if isinstance(error, SMTPResponseException) and 400 <= error.code < 600:
        return ResultadoSMTP.RECUPERABLE if error.code < 500 else ResultadoSMTP.PERMANENTE
    if data_iniciado:
        return ResultadoSMTP.INCIERTO
    if isinstance(error, (SSLCertVerificationError, SMTPNotSupported)) or isinstance(error.__cause__, SSLCertVerificationError):
        return ResultadoSMTP.PERMANENTE
    return ResultadoSMTP.RECUPERABLE if isinstance(error, (OSError, TimeoutError)) else ResultadoSMTP.PERMANENTE


async def enviar_resultado(reserva) -> ResultadoSMTP:
    """Solo el contexto reservado por esta guardia, una vez y antes de liberarla."""
    guardia = exigir_guardia()
    with guardia.transporte(reserva):
        return await _enviar_resultado(reserva.correo_destino, reserva.nombre_trabajador,
            reserva.resultado, reserva.tipo, reserva.fecha_ultimo_intento)


async def _enviar_resultado(destinatario: str, nombre: str,
                          resultado: EvaluacionIMCResponse | EvaluacionSaltoVerticalResponse,
                          tipo: TipoNotificacion, fecha_reserva: datetime) -> ResultadoSMTP:
    """Cancelación externa se propaga; finally aborta el socket antes de salir.

    El futuro worker debe mantener exclusión emisor/recuperación durante toda
    esta llamada y su finalización. La fecha de reserva sola no es esa exclusión.
    """
    exigir_transporte()
    cliente, transporte, data_iniciado = None, None, False
    try:
        settings = get_settings()
        configuracion = configurar_correo()  # Incluye MAIL_ENABLED/certificados; OTP intacto.
        ahora = ahora_peru().replace(tzinfo=None)
        restante = (fecha_reserva + timedelta(seconds=settings.MAIL_RESERVATION_TIMEOUT_SECONDS) - ahora).total_seconds()
        if fecha_reserva > ahora or restante <= settings.MAIL_SEND_TIMEOUT_SECONDS + MARGEN_FINALIZACION_SECONDS:
            return ResultadoSMTP.RECUPERABLE  # No se inició comunicación SMTP.
        loop = asyncio.get_running_loop()
        limite = loop.time() + settings.MAIL_SEND_TIMEOUT_SECONDS
        async with asyncio.timeout_at(limite):
            mensaje = await preparar_resultado(configuracion, destinatario, nombre, resultado, tipo)
            # Jinja2/MIME son síncronos; comprobar presupuesto antes de iniciar IO.
            if loop.time() >= limite:
                return ResultadoSMTP.RECUPERABLE
            cliente = SMTP(hostname=configuracion.MAIL_SERVER, port=configuracion.MAIL_PORT,
                timeout=settings.MAIL_SEND_TIMEOUT_SECONDS, use_tls=configuracion.MAIL_SSL_TLS,
                start_tls=configuracion.MAIL_STARTTLS, validate_certs=True)
            await cliente.connect()
            transporte = cliente.transport  # data() puede cerrar y borrar esta referencia ante timeout.
            if configuracion.USE_CREDENTIALS:
                await cliente.login(configuracion.MAIL_USERNAME, configuracion.MAIL_PASSWORD.get_secret_value())
            await cliente.mail(str(configuracion.MAIL_FROM))
            await cliente.rcpt(destinatario)
            if loop.time() >= limite:
                return ResultadoSMTP.RECUPERABLE
            data_iniciado = True  # A partir de DATA, desconexión/timeout no prueban rechazo.
            respuesta = await cliente.data(mensaje.as_bytes())
            if respuesta.code != 250:
                return ResultadoSMTP.INCIERTO
            return ResultadoSMTP.ACEPTADO
    except Exception as error:
        return _clasificar(error, data_iniciado)
    finally:
        if cliente is not None:
            # close() drena buffers; abort() descarta escrituras pendientes.
            transporte = transporte or cliente.transport
            try:
                try:
                    if transporte is not None:
                        transporte.abort()
                finally:
                    cliente.close()
            except BaseException:
                exigir_guardia(sin_transporte=False).retener_por_cierre_incierto()
                raise
        # Sin QUIT: no degradar aceptación DATA conocida por fallo/espera de cierre.
