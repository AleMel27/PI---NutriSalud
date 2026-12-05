"""Coordinador secuencial: python -m app.workers.notificaciones."""
from functools import partial
import logging
import signal
from threading import Event

from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, TimeoutError as PoolTimeout

from app.core.config import get_settings
from app.core.database import SessionLocal, dispose_engine, get_engine
from app.core.exceptions import AppError
from app.schemas.paginacion import PaginacionParams
from app.services import notificacion_correo_service as service
from app.utils.correo import configurar_correo
from app.utils.correo_resultados import MARGEN_FINALIZACION_SECONDS


logger = logging.getLogger('nutrisalud.notificaciones')
_CANDIDATO_CAMBIADO = {'RESERVA_NO_VIGENTE', 'NOTIFICACION_NO_ENCONTRADA',
    'DESTINATARIO_INACTIVO', 'DESTINATARIO_NO_VIGENTE', 'RESULTADO_NO_DISPONIBLE'}
_MYSQL_RECUPERABLE = {1040, 1203, 1205, 1213, 2002, 2003, 2006, 2013, 2055}


def _mysql_recuperable(error):
    if isinstance(error, PoolTimeout) or error.connection_invalidated:
        return True
    return (isinstance(error, (OperationalError, InterfaceError))
            and bool(error.orig.args) and error.orig.args[0] in _MYSQL_RECUPERABLE)


def ciclo(sesiones, detener: Event) -> bool:
    """True permite otro lote inmediato; False exige sondeo con espera."""
    progreso, incidencia = False, False
    settings = get_settings()
    if not settings.MAIL_ENABLED:
        return False
    params = PaginacionParams(size=settings.MAX_PAGE_SIZE)
    for listar, operar in ((service.listar_vencidas, service.recuperar_segura),
                          (service.listar_disponibles, service.procesar_una)):
        if detener.is_set() or not settings.MAIL_ENABLED:
            return False
        with sesiones() as db:
            filas = listar(db, params)
        for fila in filas:
            if detener.is_set() or not settings.MAIL_ENABLED:
                return False
            try:
                operar(sesiones, fila.id_notificacion)
                progreso = True
            except AppError as error:
                if error.code not in _CANDIDATO_CAMBIADO:
                    raise
                # No alterar estados ni consumir intentos de candidatos rechazados.
                logger.warning('Candidato no disponible; se revisará en otro sondeo')
                incidencia = True
    return progreso and not incidencia


def ejecutar(sesiones, detener: Event) -> None:
    settings = get_settings()
    settings.validar_coherencia()
    if not settings.MAIL_ENABLED:
        logger.info('Correo deshabilitado; worker inactivo')
        return
    configurar_correo()  # Validación existente, sin conectar ni enviar.
    if settings.MAIL_SEND_TIMEOUT_SECONDS + MARGEN_FINALIZACION_SECONDS >= settings.MAIL_RESERVATION_TIMEOUT_SECONDS:
        raise AppError(503, 'El plazo de reserva no permite un envío seguro', 'CONFIGURACION_WORKER_INVALIDA')
    try:
        while not detener.is_set() and settings.MAIL_ENABLED:
            try:
                continuar = ciclo(sesiones, detener)
            except AppError as error:
                if error.code != 'EMISOR_OCUPADO':
                    raise
                logger.info('Emisor ocupado; esperando siguiente sondeo')
                continuar = False
            except (DBAPIError, PoolTimeout) as error:
                if not _mysql_recuperable(error):
                    raise
                logger.warning('MySQL temporalmente no disponible; esperando siguiente sondeo')
                continuar = False
            if not continuar:
                detener.wait(settings.MAIL_WORKER_POLL_INTERVAL_SECONDS)
    except KeyboardInterrupt:
        detener.set()
    logger.info('Worker detenido ordenadamente')


def main() -> int:
    detener, previos = Event(), {}
    motor_iniciado, salida = False, 0
    try:
        settings = get_settings()
        logging.basicConfig(level=settings.LOG_LEVEL, format='%(levelname)s %(name)s: %(message)s')
        if not settings.MAIL_ENABLED:
            logger.info('Correo deshabilitado; worker inactivo')
        else:
            def solicitar_cierre(numero, marco):
                detener.set()  # No interrumpir SMTP ni liberar guardia desde la señal.
            for numero in (signal.SIGINT, signal.SIGTERM, getattr(signal, 'SIGBREAK', None)):
                if numero is not None:
                    previos[numero] = signal.signal(numero, solicitar_cierre)
            sesiones = partial(SessionLocal, bind=get_engine())
            motor_iniciado = True
            ejecutar(sesiones, detener)
    except KeyboardInterrupt:
        detener.set()
        logger.info('Cierre solicitado; worker detenido')
    except Exception:
        # Fallar detenido, nunca continuar tras exclusión/cierre/configuración dudosos.
        logger.error('Worker detenido por un error no recuperable')
        salida = 1
    finally:
        try:
            if motor_iniciado:
                dispose_engine()
        except Exception:
            logger.error('No se pudo completar el cierre de recursos del worker')
            salida = 1
        for numero, anterior in previos.items():
            try:
                signal.signal(numero, anterior)
            except (OSError, ValueError):
                logger.error('No se pudo restaurar una señal del worker')
                salida = 1
    return salida


if __name__ == '__main__':
    raise SystemExit(main())
