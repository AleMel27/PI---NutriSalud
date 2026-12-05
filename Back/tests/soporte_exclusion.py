"""Procesos de prueba con stdlib; IO SMTP siempre simulado y esperas acotadas."""
import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile


def propietario(canal, ruta, directorio=None):
    from app.utils import exclusion_notificaciones as e
    from app.core.exceptions import AppError
    e.RUTA_BLOQUEO=Path(ruta)
    if directorio:os.chdir(directorio)
    try:
        with e.GuardiaNotificaciones() as guardia:
            canal.send(('ADQUIRIDO',os.get_inheritable(guardia._fd)))
            if not canal.poll(12):raise TimeoutError('Control de prueba ausente')
            if canal.recv()=='ABRUPTO':os._exit(7)
        canal.send(('LIBERADO',))
    except AppError as error:canal.send((error.code,))
    finally:canal.close()


def probar(canal,ruta):
    from app.utils import exclusion_notificaciones as e
    from app.core.exceptions import AppError
    e.RUTA_BLOQUEO=Path(ruta)
    try:
        with e.GuardiaNotificaciones():canal.send('ADQUIRIDO')
    except AppError as error:canal.send(error.code)
    finally:canal.close()


def hijo_fork(canal):
    from app.utils import exclusion_notificaciones as e
    from app.core.exceptions import AppError
    try:e.exigir_guardia();canal.send(False)
    except AppError:canal.send(not e._abiertas)
    finally:canal.close()


def iniciar(funcion,*args,contexto='spawn'):
    ctx=multiprocessing.get_context(contexto)
    padre,hijo=ctx.Pipe()
    proceso=ctx.Process(target=funcion,args=(hijo,*args))
    proceso.start();hijo.close()
    return proceso,padre


def recibir(canal):
    if not canal.poll(8):raise AssertionError('Proceso sin respuesta dentro del límite')
    return canal.recv()


def cerrar(proceso,canal):
    try:
        proceso.join(2)
        if proceso.is_alive():proceso.terminate();proceso.join(3)
        if proceso.is_alive():proceso.kill();proceso.join(3)
        assert not proceso.is_alive()
    finally:canal.close();proceso.close()


def verificar_linux():
    from app.utils import exclusion_notificaciones as e
    assert os.name=='posix'
    with tempfile.TemporaryDirectory(prefix='nutri-lock-linux-') as carpeta:
        ruta=Path(carpeta)/'notificaciones.lock';e.RUTA_BLOQUEO=ruta
        with e.GuardiaNotificaciones() as guardia:
            assert not os.get_inheritable(guardia._fd)
            p,c=iniciar(probar,str(ruta))
            try:assert recibir(c)=='EMISOR_OCUPADO'
            finally:cerrar(p,c)
            p,c=iniciar(hijo_fork,contexto='fork')
            try:assert recibir(c) is True
            finally:cerrar(p,c)
            p,c=iniciar(probar,str(ruta))
            try:assert recibir(c)=='EMISOR_OCUPADO'
            finally:cerrar(p,c)
        p,c=iniciar(propietario,str(ruta),carpeta)
        try:
            assert recibir(c)==('ADQUIRIDO',False)
            c.send('ABRUPTO');p.join(3);assert p.exitcode==7
        finally:cerrar(p,c)
        p,c=iniciar(probar,str(ruta))
        try:assert recibir(c)=='ADQUIRIDO'
        finally:cerrar(p,c)
        assert ruta.exists()
    print(json.dumps({'sistema':'Linux/WSL','mecanismo':'fcntl.flock','exclusion_spawn':True,
        'fork_sin_herencia':True,'terminacion_abrupta_y_readquisicion':True,'archivo_persistente':True}))




def suspender(proceso,reanudar=False):
    if os.name=='nt':
        import ctypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.argtypes=[ctypes.c_uint32,ctypes.c_int,ctypes.c_uint32]
        kernel.OpenProcess.restype=ctypes.c_void_p
        kernel.CloseHandle.argtypes=[ctypes.c_void_p]
        handle=kernel.OpenProcess(0x0800,False,proceso.pid)
        if not handle:raise ctypes.WinError(ctypes.get_last_error())
        try:
            funcion=getattr(ctypes.WinDLL('ntdll'),'NtResumeProcess' if reanudar else 'NtSuspendProcess')
            funcion.argtypes=[ctypes.c_void_p];funcion.restype=ctypes.c_long
            assert funcion(handle)==0
        finally:kernel.CloseHandle(handle)
    else:
        import signal
        os.kill(proceso.pid,signal.SIGCONT if reanudar else signal.SIGSTOP)


def emisor_mysql(canal,identificador):
    import asyncio
    from types import SimpleNamespace
    from sqlalchemy import create_engine,event,text
    from sqlalchemy.orm import sessionmaker
    from fastapi_mail import ConnectionConfig
    from app.core.config import BACKEND_ROOT,get_settings
    from app.core.exceptions import AppError
    from app.services import notificacion_correo_service as n
    from app.utils import correo_resultados as c
    from tests.integration.seguridad import url_pruebas,validar_estructura
    settings=get_settings()
    motor=create_engine(url_pruebas(settings),hide_parameters=True,
        connect_args={'init_command':"SET time_zone = '-05:00'",'connect_timeout':3,'read_timeout':3,'write_timeout':3})
    @event.listens_for(motor,'connect')
    def proteger(conexion,registro):
        with conexion.cursor() as cursor:
            cursor.execute('SELECT DATABASE()')
            assert cursor.fetchone()[0]=='nutrisalud_test_db'
    try:
        with motor.connect() as conexion:validar_estructura(conexion)
        config=settings.model_copy(update={'MAIL_ENABLED':True,'MAIL_RESERVATION_TIMEOUT_SECONDS':2,'MAIL_SEND_TIMEOUT_SECONDS':0.4})
        n.get_settings=lambda:config;c.get_settings=lambda:config;c.MARGEN_FINALIZACION_SECONDS=0.01
        c.configurar_correo=lambda:ConnectionConfig(MAIL_USERNAME='sintetico',MAIL_PASSWORD='sintetica',
            MAIL_FROM='nutrisalud@example.com',MAIL_PORT=587,MAIL_SERVER='smtp.example.com',
            MAIL_STARTTLS=True,MAIL_SSL_TLS=False,TEMPLATE_FOLDER=BACKEND_ROOT/'app/templates/emails')
        class SMTPFicticio:
            def __init__(self,**kwargs):self.transport=SimpleNamespace(abort=lambda:None)
            async def connect(self):pass
            async def login(self,*args):pass
            async def mail(self,*args):pass
            async def rcpt(self,*args):pass
            async def data(self,*args):
                canal.send(('SMTP_ACTIVO',))
                try:await asyncio.Event().wait()
                finally:canal.send(('TRANSPORTE_TERMINADO',))
            def close(self):pass
        c.SMTP=SMTPFicticio
        n.procesar_una(sessionmaker(bind=motor,autoflush=False,expire_on_commit=True),identificador)
        canal.send(('CONFIRMADO',))
    except AppError as error:canal.send((error.code,))
    except BaseException as error:canal.send(('ERROR',type(error).__name__))
    finally:
        assert motor.pool.checkedout()==0
        motor.dispose();canal.close()


def cierre_incierto(canal,ruta):
    from app.utils import exclusion_notificaciones as e,correo_resultados as c
    from app.schemas.notificacion_correo import NotificacionReservaInterna
    from app.schemas.evaluacion_imc import EvaluacionIMCResponse
    from tests.unit.datos import FECHA,IMC_RESPUESTA
    from types import SimpleNamespace
    from unittest.mock import AsyncMock,Mock
    import asyncio
    e.RUTA_BLOQUEO=Path(ruta)
    g=e.GuardiaNotificaciones();g.__enter__()
    reserva=NotificacionReservaInterna(id_notificacion=1,tipo='RESULTADO',asunto='Prueba',
        fecha_ultimo_intento=FECHA,reserva_token='a'*32,correo_destino='persona@example.com',
        nombre_trabajador='Persona',resultado=EvaluacionIMCResponse(**IMC_RESPUESTA))
    g.vincular_reserva(reserva)
    # Ejecutar el finally real aunque configurar_correo sea ficticio.
    config=SimpleNamespace(MAIL_SERVER='smtp.example.com',MAIL_PORT=587,MAIL_SSL_TLS=False,
        MAIL_STARTTLS=True,USE_CREDENTIALS=False,MAIL_FROM='nutrisalud@example.com')
    c.configurar_correo=lambda:config
    c.get_settings=lambda:SimpleNamespace(MAIL_RESERVATION_TIMEOUT_SECONDS=120,MAIL_SEND_TIMEOUT_SECONDS=30)
    from datetime import timezone,timedelta
    c.ahora_peru=lambda:FECHA.replace(tzinfo=timezone(timedelta(hours=-5)))
    c.preparar_resultado=AsyncMock(return_value=Mock(as_bytes=lambda:b'sintetico'))
    cliente=SimpleNamespace(transport=SimpleNamespace(abort=Mock(side_effect=OSError('ficticio'))),close=Mock())
    from aiosmtplib.response import SMTPResponse
    for nombre in ['connect','mail','rcpt','data']:setattr(cliente,nombre,AsyncMock(return_value=SMTPResponse(250,'OK')))
    c.SMTP=lambda **kwargs:cliente
    try:asyncio.run(c.enviar_resultado(reserva))
    except OSError:pass
    try:g.__exit__(None,None,None)
    except e.AppError:canal.send(('RETENIDO',bool(cliente.close.called),bool(g._transportes)))
    if canal.poll(8):canal.recv()
    canal.close()  # Solo la terminación del proceso libera este cierre incierto.


if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    verificar_linux()
