"""Worker real en proceso propio: únicamente TEST y SMTP simulado."""
def ejecutar_worker(canal,identificadores,detener,liberar,activos,maximo):
    from types import SimpleNamespace
    import logging
    from sqlalchemy import create_engine,event
    from sqlalchemy.orm import Session,sessionmaker,with_loader_criteria
    from aiosmtplib.response import SMTPResponse
    from app.core.config import get_settings,Settings
    from app.models.notificacion_correo import NotificacionCorreo
    from app.services import notificacion_correo_service as n
    from app.utils import correo,correo_resultados as c
    from app.workers import notificaciones as w
    from tests.integration.seguridad import url_pruebas,validar_estructura
    real=get_settings()
    motor=create_engine(url_pruebas(real),hide_parameters=True,
        connect_args={'init_command':"SET time_zone = '-05:00'",'connect_timeout':3,'read_timeout':3,'write_timeout':3})
    @event.listens_for(motor,'connect')
    def proteger(conexion,registro):
        with conexion.cursor() as cursor:
            cursor.execute('SELECT DATABASE()')
            assert cursor.fetchone()[0]=='nutrisalud_test_db'
    def acotar(contexto):
        if contexto.is_select:
            contexto.statement=contexto.statement.options(with_loader_criteria(NotificacionCorreo,
                NotificacionCorreo.id_notificacion.in_(identificadores)))
    class Registro(logging.Handler):
        def emit(self,registro):
            if registro.getMessage()=='Emisor ocupado; esperando siguiente sondeo':canal.send(('CONTENCION',))
    handler=Registro()
    event.listen(Session,'do_orm_execute',acotar)
    try:
        with motor.connect() as conexion:validar_estructura(conexion)
        config=Settings(_env_file=None,DB_USER='sintetico',MAIL_ENABLED=True,MAIL_SERVER='smtp.example.com',
            MAIL_FROM='nutrisalud@example.com',MAIL_USERNAME='sintetico',MAIL_PASSWORD='sintetica')
        # Intervalo breve exclusivamente para procesos de prueba acotados.
        config.MAIL_WORKER_POLL_INTERVAL_SECONDS=0.05
        for modulo in [n,w,c,correo]:modulo.get_settings=lambda:config
        w.logger.addHandler(handler);w.logger.setLevel(logging.INFO)
        class SMTPFicticio:
            def __init__(self,**kwargs):self.transport=SimpleNamespace(abort=lambda:None)
            async def connect(self):pass
            async def login(self,*args):pass
            async def mail(self,*args):pass
            async def rcpt(self,*args):pass
            async def data(self,*args):
                with activos.get_lock():
                    activos.value+=1
                    maximo.value=max(maximo.value,activos.value)
                try:
                    canal.send(('SMTP',))
                    assert liberar.wait(6)
                    return SMTPResponse(250,'OK')
                finally:
                    with activos.get_lock():activos.value-=1
            def close(self):pass
        c.SMTP=SMTPFicticio
        original=n.procesar_una
        def procesar(sesiones,identificador):
            salida=original(sesiones,identificador)
            canal.send(('CONFIRMADO',))
            return salida
        n.procesar_una=procesar
        w.ejecutar(sessionmaker(bind=motor,autoflush=False,expire_on_commit=True),detener)
        canal.send(('SALIDA',0))
    except BaseException as error:canal.send(('ERROR',type(error).__name__))
    finally:
        w.logger.removeHandler(handler)
        event.remove(Session,'do_orm_execute',acotar)
        assert motor.pool.checkedout()==0
        motor.dispose();canal.close()
