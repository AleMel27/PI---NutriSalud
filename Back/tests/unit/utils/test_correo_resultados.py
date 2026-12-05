import asyncio
from datetime import timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiosmtplib import SMTP
from aiosmtplib.errors import (SMTPAuthenticationError, SMTPConnectError, SMTPDataError, SMTPNotSupported,
    SMTPRecipientRefused, SMTPResponseException, SMTPServerDisconnected, SMTPReadTimeoutError)
from aiosmtplib.protocol import SMTPProtocol
from aiosmtplib.response import SMTPResponse
from ssl import SSLCertVerificationError

from app.core.config import Settings
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalResponse
from app.utils import correo, correo_resultados as c
from tests.unit.datos import FECHA, IMC_RESPUESTA, SALTO_RESPUESTA


PREVENTIVO = "Los resultados de esta evaluación tienen carácter informativo y preventivo, y no constituyen un diagnóstico médico. Si tienes dudas, identificas resultados fuera de los rangos de referencia o presentas alguna molestia, te recomendamos consultar con un profesional médico de NutriSalud para recibir una orientación personalizada."


@pytest.fixture
def entorno(monkeypatch):
    config=Settings(_env_file=None,DB_USER='sintetico',MAIL_ENABLED=True,MAIL_SERVER='smtp.example.com',
                    MAIL_FROM='nutrisalud@example.com',MAIL_USERNAME='ficticio',MAIL_PASSWORD='secreto-sintetico')
    monkeypatch.setattr(c,'get_settings',lambda:config)
    monkeypatch.setattr(correo,'get_settings',lambda:config)
    monkeypatch.setattr(c,'ahora_peru',lambda:FECHA.replace(tzinfo=timezone(timedelta(hours=-5))))
    return config


def resultado(dominio='IMC'):
    datos=dict(IMC_RESPUESTA if dominio=='IMC' else SALTO_RESPUESTA)
    datos['evaluacion']=dict(datos['evaluacion'],observaciones='OBSERVACION_PRIVADA_SINTETICA')
    return (EvaluacionIMCResponse if dominio=='IMC' else EvaluacionSaltoVerticalResponse)(**datos)


def enviar(fecha=FECHA):
    from app.schemas.notificacion_correo import NotificacionReservaInterna
    from app.utils.exclusion_notificaciones import exigir_guardia
    reserva=NotificacionReservaInterna(id_notificacion=1,tipo='RESULTADO',asunto='Prueba',
        fecha_ultimo_intento=fecha,reserva_token='a'*32,correo_destino='persona@example.com',
        nombre_trabajador='<Persona & ejemplo>',resultado=resultado())
    exigir_guardia().vincular_reserva(reserva)
    return c.enviar_resultado(reserva)


def html(mensaje):
    return next(p.get_payload(decode=True).decode('utf-8') for p in mensaje.walk() if p.get_content_type()=='text/html')


@pytest.mark.parametrize('dominio',['IMC','SALTO'])
@pytest.mark.parametrize('tipo',['RESULTADO','CORRECCION'])
def test_cuatro_plantillas_valores_privacidad_y_escape(entorno,dominio,tipo):
    mensaje=asyncio.run(c.preparar_resultado(correo.configurar_correo(),'persona@example.com','<Persona & ejemplo>',resultado(dominio),tipo))
    contenido=html(mensaje)
    assert PREVENTIVO in contenido and '29/11/2026 12:00' in contenido and 'hora de Perú' in contenido
    assert '&lt;Persona &amp; ejemplo&gt;' in contenido and '<Persona' not in contenido
    for prohibido in ['OBSERVACION_PRIVADA','id_evaluacion','id_autorizacion','reserva_token','DNI','<script','http://','https://']:
        assert prohibido not in contenido
    if dominio=='IMC':
        for valor in ['70.50 kg','1.72 m','23.83 kg/m²','Ejemplo técnico']:assert valor in contenido
    else:
        for valor in ['70.00 kg','200.0 cm','250.0 cm','50.0 cm','4151.00 W']:assert valor in contenido
    assert ('Actualización de resultados' in contenido)==(tipo=='CORRECCION')
    if tipo=='CORRECCION':
        assert 'Utiliza esta versión' in contenido and 'recibiste' not in contenido and 'enviamos antes' not in contenido
    assert mensaje['Subject']==('Actualización de evaluación NutriSalud' if tipo=='CORRECCION' else 'Resultados de evaluación NutriSalud')
    assert '23.83' not in mensaje['Subject'] and 'IMC' not in mensaje['Subject']


def test_clasificacion_html_tambien_se_escapa(entorno):
    dto=resultado();dto.clasificacion.nombre='<b>Ejemplo</b>'
    mensaje=asyncio.run(c.preparar_resultado(correo.configurar_correo(),'persona@example.com','Persona',dto,'RESULTADO'))
    assert '&lt;b&gt;Ejemplo&lt;/b&gt;' in html(mensaje) and '<b>Ejemplo</b>' not in html(mensaje)


@pytest.fixture
def smtp(monkeypatch):
    cliente=SimpleNamespace(transport=Mock(),close=Mock())
    for nombre in ['connect','login','mail','rcpt','data']:
        setattr(cliente,nombre,AsyncMock(return_value=SMTPResponse(250,'aceptado')))
    constructor=Mock(return_value=cliente)
    monkeypatch.setattr(c,'SMTP',constructor)
    return SimpleNamespace(cliente=cliente,constructor=constructor)


def test_aceptado_sin_reintentos_quit_ni_logs(entorno,smtp,caplog):
    assert asyncio.run(enviar())==c.ResultadoSMTP.ACEPTADO
    for fase in ['connect','login','mail','rcpt','data']:getattr(smtp.cliente,fase).assert_awaited_once()
    smtp.cliente.transport.abort.assert_called_once();smtp.cliente.close.assert_called_once()
    assert 'secreto-sintetico' not in caplog.text and 'OBSERVACION_PRIVADA' not in caplog.text
    assert smtp.constructor.call_args.kwargs['validate_certs']
    assert smtp.cliente.mail.call_args.args==('nutrisalud@example.com',)
    assert smtp.cliente.rcpt.call_args.args==('persona@example.com',)


def test_sin_credenciales_opcionales(entorno,smtp):
    entorno.MAIL_USE_CREDENTIALS=False
    assert asyncio.run(enviar())==c.ResultadoSMTP.ACEPTADO
    smtp.cliente.login.assert_not_awaited()


@pytest.mark.parametrize('fase,error,esperado',[
    ('connect',SMTPConnectError('secreto-sintetico'),'RECUPERABLE'),
    ('connect',SSLCertVerificationError('secreto-sintetico'),'PERMANENTE'),
    ('connect',SMTPNotSupported('secreto-sintetico'),'PERMANENTE'),
    ('login',SMTPAuthenticationError(535,'secreto-sintetico'),'PERMANENTE'),
    ('login',SMTPAuthenticationError(454,'secreto-sintetico'),'RECUPERABLE'),
    ('rcpt',SMTPRecipientRefused(450,'secreto-sintetico','persona@example.com'),'RECUPERABLE'),
    ('rcpt',SMTPRecipientRefused(550,'secreto-sintetico','persona@example.com'),'PERMANENTE'),
    ('mail',SMTPServerDisconnected('secreto-sintetico'),'RECUPERABLE'),
    ('data',SMTPDataError(451,'secreto-sintetico'),'RECUPERABLE'),
    ('data',SMTPDataError(554,'secreto-sintetico'),'PERMANENTE'),
    ('data',SMTPResponseException(999,'secreto-sintetico'),'INCIERTO'),
    ('data',SMTPServerDisconnected('secreto-sintetico'),'INCIERTO'),
    ('data',SMTPReadTimeoutError('secreto-sintetico'),'INCIERTO'),
    ('data',RuntimeError('secreto-sintetico'),'INCIERTO'),
    ('mail',ValueError('451 recuperable? secreto-sintetico'),'PERMANENTE'),
])
def test_clasificar_por_tipo_respuesta_y_fase(entorno,smtp,fase,error,esperado,caplog):
    getattr(smtp.cliente,fase).side_effect=error
    assert asyncio.run(enviar())==esperado
    assert getattr(smtp.cliente,fase).await_count==1 and 'secreto-sintetico' not in caplog.text
    smtp.cliente.transport.abort.assert_called_once();smtp.cliente.close.assert_called_once()


def test_certificado_envuelto_no_se_clasifica_por_texto(entorno,smtp):
    error=SMTPConnectError('ficticio');error.__cause__=SSLCertVerificationError('ficticio')
    smtp.cliente.connect.side_effect=error
    assert asyncio.run(enviar())==c.ResultadoSMTP.PERMANENTE


@pytest.mark.parametrize('edad',[-1,85,86,120,121])
def test_tiempo_restante_insuficiente_o_fecha_futura_sin_smtp(entorno,smtp,edad):
    assert asyncio.run(enviar(FECHA-timedelta(seconds=edad)))==c.ResultadoSMTP.RECUPERABLE
    smtp.constructor.assert_not_called()


def test_limite_estricto_con_margen(entorno,smtp):
    assert asyncio.run(enviar(FECHA-timedelta(seconds=84)))==c.ResultadoSMTP.ACEPTADO


def test_mail_deshabilitado_no_abre_conexion(entorno,smtp):
    entorno.MAIL_ENABLED=False
    assert asyncio.run(enviar())==c.ResultadoSMTP.PERMANENTE
    smtp.constructor.assert_not_called()


def test_renderizado_invalido_no_abre_smtp(entorno,smtp,monkeypatch):
    monkeypatch.setattr(c,'preparar_resultado',AsyncMock(side_effect=ValueError('dato privado')))
    assert asyncio.run(enviar())==c.ResultadoSMTP.PERMANENTE
    smtp.constructor.assert_not_called()


def test_respuesta_inesperada_data_es_incierta(entorno,smtp):
    smtp.cliente.data.return_value=SMTPResponse(999,'ficticio')
    assert asyncio.run(enviar())==c.ResultadoSMTP.INCIERTO


@pytest.mark.parametrize('fase',['connect','login','mail','rcpt','data'])
@pytest.mark.parametrize('cancelar',[False,True])
def test_timeout_total_cancelacion_finaliza_corutina_y_aborta(entorno,smtp,monkeypatch,fase,cancelar):
    entorno.MAIL_SEND_TIMEOUT_SECONDS=0.05  # Deadline breve solo para IO simulado.
    monkeypatch.setattr(c,'preparar_resultado',AsyncMock(return_value=Mock(as_bytes=lambda:b'contenido sintetico')))
    async def ejecutar():
        inicio,fin=asyncio.Event(),asyncio.Event()
        async def detenido(*args):
            inicio.set()
            try:await asyncio.Event().wait()
            finally:fin.set()
        getattr(smtp.cliente,fase).side_effect=detenido
        tarea=asyncio.create_task(enviar())
        await asyncio.wait_for(inicio.wait(),1)
        if cancelar:tarea.cancel()
        if cancelar:
            with pytest.raises(asyncio.CancelledError):await tarea
        else:assert await tarea==('INCIERTO' if fase=='data' else 'RECUPERABLE')
        assert fin.is_set() and tarea.done()
        await asyncio.sleep(0)
        assert not [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    asyncio.run(ejecutar())
    smtp.cliente.transport.abort.assert_called_once();smtp.cliente.close.assert_called_once()


@pytest.mark.parametrize('cancelar',[False,True])
def test_protocolo_aiosmtplib_real_sin_escrituras_posteriores(entorno,monkeypatch,cancelar):
    # Frontera de IO en memoria; SMTP.data y SMTPProtocol reales, sin servidor externo.
    entorno.MAIL_SEND_TIMEOUT_SECONDS=0.05
    monkeypatch.setattr(c,'preparar_resultado',AsyncMock(return_value=Mock(as_bytes=lambda:b'contenido sintetico')))
    async def ejecutar():
        cuerpo=asyncio.Event();escrituras=[]
        class Transporte(asyncio.Transport):
            def get_extra_info(self,*args):return None
            def is_closing(self):return self.cerrado
            def close(self):self.cerrado=True
            def abort(self):self.abortado=True;self.cerrado=True
            def write(self,datos):
                assert not self.abortado
                escrituras.append(datos)
                if datos==b'DATA\r\n':asyncio.get_running_loop().call_soon(protocolo.data_received,b'354 continuar\r\n')
                elif datos.endswith(b'.\r\n'):cuerpo.set()  # Sin respuesta final: aceptación desconocida.
                else:asyncio.get_running_loop().call_soon(protocolo.data_received,b'250 OK\r\n')
        transporte=Transporte();transporte.cerrado=False;transporte.abortado=False
        protocolo=SMTPProtocol(loop=asyncio.get_running_loop());protocolo.connection_made(transporte)
        async def conectar(cliente):
            cliente.loop=asyncio.get_running_loop();cliente.protocol=protocolo;cliente.transport=transporte
            cliente.last_ehlo_response=SMTPResponse(250,'OK')
        monkeypatch.setattr(SMTP,'connect',conectar)
        monkeypatch.setattr(SMTP,'login',AsyncMock())
        tarea=asyncio.create_task(enviar());await asyncio.wait_for(cuerpo.wait(),1)
        if cancelar:
            tarea.cancel()
            with pytest.raises(asyncio.CancelledError):await tarea
        else:assert await tarea==c.ResultadoSMTP.INCIERTO
        assert transporte.abortado
        cantidad=len(escrituras)
        await asyncio.sleep(0);await asyncio.sleep(0)
        assert len(escrituras)==cantidad and sum(x.endswith(b'.\r\n') for x in escrituras)==1
        assert not [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    asyncio.run(ejecutar())


def test_deadline_unico_acumulado_no_timeout_por_comando(entorno,smtp,monkeypatch):
    entorno.MAIL_SEND_TIMEOUT_SECONDS=0.05
    monkeypatch.setattr(c,'preparar_resultado',AsyncMock(return_value=Mock(as_bytes=lambda:b'sintetico')))
    async def fase_lenta(*args):
        loop=asyncio.get_running_loop();espera=loop.create_future()
        temporizador=loop.call_later(0.03,espera.set_result,None)
        try:await espera
        finally:temporizador.cancel()
    smtp.cliente.connect.side_effect=fase_lenta;smtp.cliente.login.side_effect=fase_lenta
    assert asyncio.run(enviar())==c.ResultadoSMTP.RECUPERABLE
    smtp.cliente.connect.assert_awaited_once();smtp.cliente.login.assert_awaited_once();smtp.cliente.mail.assert_not_awaited()


def test_presupuesto_agotado_en_renderizado_no_inicia_io(entorno,smtp,monkeypatch):
    async def ejecutar():
        actual=asyncio.get_running_loop();original=actual.time
        async def avanzar(*args):
            monkeypatch.setattr(actual,'time',lambda:original()+31)
            return Mock(as_bytes=lambda:b'sintetico')
        monkeypatch.setattr(c,'preparar_resultado',avanzar)
        try:assert await enviar()==c.ResultadoSMTP.RECUPERABLE
        finally:monkeypatch.setattr(actual,'time',original)
    asyncio.run(ejecutar());smtp.constructor.assert_not_called()


def test_conexion_fallida_sin_transporte_tambien_se_cierra(entorno,smtp):
    smtp.cliente.transport=None;smtp.cliente.connect.side_effect=SMTPConnectError('ficticio')
    assert asyncio.run(enviar())==c.ResultadoSMTP.RECUPERABLE
    smtp.cliente.close.assert_called_once();smtp.cliente.data.assert_not_awaited()


def test_cancelar_connect_real_espera_tarea_interna(entorno,monkeypatch):
    monkeypatch.setattr(c,'preparar_resultado',AsyncMock(return_value=Mock(as_bytes=lambda:b'sintetico')))
    monkeypatch.setattr(SMTP,'_get_default_local_hostname',AsyncMock(return_value='equipo.example.com'))
    async def ejecutar():
        inicio,fin=asyncio.Event(),asyncio.Event()
        async def conectar(*args,**kwargs):
            inicio.set()
            try:await asyncio.Event().wait()
            finally:fin.set()
        loop=asyncio.get_running_loop();monkeypatch.setattr(loop,'create_connection',conectar)
        tarea=asyncio.create_task(enviar())
        await asyncio.wait_for(inicio.wait(),1);tarea.cancel()
        with pytest.raises(asyncio.CancelledError):await tarea
        assert fin.is_set()
        await asyncio.sleep(0)
        assert not [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    asyncio.run(ejecutar())


def test_no_inicia_data_si_presupuesto_vence_en_rcpt(entorno,smtp,monkeypatch):
    async def ejecutar():
        loop=asyncio.get_running_loop();original=loop.time
        async def avanzar(*args):monkeypatch.setattr(loop,'time',lambda:original()+31)
        smtp.cliente.rcpt.side_effect=avanzar
        try:assert await enviar()==c.ResultadoSMTP.RECUPERABLE
        finally:monkeypatch.setattr(loop,'time',original)
    asyncio.run(ejecutar());smtp.cliente.data.assert_not_awaited()


@pytest.fixture(autouse=True)
def exclusion_del_caso():
    from app.utils.exclusion_notificaciones import GuardiaNotificaciones
    with GuardiaNotificaciones() as guardia:
        yield guardia
