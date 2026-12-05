from datetime import timedelta, timezone
import json
from unittest.mock import Mock

import pytest
from pydantic import SecretStr
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.notificacion_correo import NotificacionCorreo
from app.models.usuario import Usuario
from app.models.trabajador import Trabajador
from app.models.evaluacion_imc import EvaluacionIMC
from app.schemas.trabajador import TrabajadorUpdate
from app.schemas.paginacion import PaginacionParams
from app.services import notificacion_correo_service as n, evaluacion_imc_service as imc, evaluacion_salto_vertical_service as salto, trabajador_service
from tests.integration.evaluaciones_datos import entorno_evaluaciones, roles_rbac, entrada_evaluacion, correccion_evaluacion


@pytest.fixture
def caso(db, entorno_evaluaciones, monkeypatch):
    e=entorno_evaluaciones
    monkeypatch.setattr(n,'ahora_peru',lambda:e.reloj.ahora.replace(tzinfo=timezone(timedelta(hours=-5))))
    salida=imc.registrar(db,entrada_evaluacion(e,imc),actor=actor(db,e,'EVALUADOR'))
    e.evaluacion=salida.id_evaluacion
    e.notificacion=db.scalar(select(NotificacionCorreo.id_notificacion).where(NotificacionCorreo.id_evaluacion==e.evaluacion))
    db.rollback()
    return e


def actor(db,e,rol='MEDICO_OCUPACIONAL'):
    return db.get(Usuario,e.actores[rol])


def fila(db,e):
    return n.repository.buscar_por_id(db,e.notificacion,bloquear=True)


def test_reserva_snapshot_privado_sin_sesion_y_auditoria(db,caso,motor_pruebas):
    e=caso
    dto=n.reservar(db,e.notificacion,actor=actor(db,e))
    assert not db.in_transaction()
    token=dto.reserva_token.get_secret_value()
    with Session(motor_pruebas) as lector:
        actual=lector.get(NotificacionCorreo,e.notificacion)
        assert (actual.estado,actual.intentos,actual.reserva_token)==('PROCESANDO',1,token)
        evento=lector.scalar(select(Auditoria).where(Auditoria.entidad=='notificacion_correo',Auditoria.id_entidad==e.notificacion))
        assert token not in json.dumps(evento.detalle) and 'reservada' not in json.dumps(evento.detalle)
    assert dto.resultado.evaluacion.observaciones is None
    assert dto.resultado.imc is not None
    assert token not in repr(dto)+dto.model_dump_json() and e.correo not in repr(dto)+dto.model_dump_json()
    assert 'resultado' not in dto.model_dump() and 'reserva_token' not in dto.model_dump()


@pytest.mark.parametrize('rol',['ADMINISTRADOR','EVALUADOR'])
def test_contexto_clinico_no_se_entrega_a_otros_roles(db,caso,rol):
    with pytest.raises(AppError) as error:n.reservar(db,caso.notificacion,actor=actor(db,caso,rol))
    assert error.value.code=='ACCESO_DENEGADO'
    assert fila(db,caso).estado=='PENDIENTE'


@pytest.mark.parametrize('problema',['empresa','trabajador','verificacion','correo'])
def test_destinatario_invalido_no_reserva(db,caso,problema):
    e=caso
    trabajador=db.get(Trabajador,e.trabajador)
    if problema=='empresa':
        from app.models.empresa import Empresa
        db.get(Empresa,e.empresa).activo=False
    elif problema=='trabajador':trabajador.activo=False
    elif problema=='verificacion':
        trabajador.correo_verificado=False;trabajador.fecha_verificacion_correo=None
    else:trabajador.correo='otro@example.com'
    db.commit()
    with pytest.raises(AppError):n.reservar(db,e.notificacion,actor=actor(db,e))
    assert fila(db,e).intentos==0


@pytest.mark.parametrize('tipo',[None,'RECUPERABLE','PERMANENTE','INCIERTO'])
def test_confirmacion_real_y_mensajes_saneados(db,caso,tipo,motor_pruebas):
    e=caso;dto=n.reservar(db,e.notificacion,actor=actor(db,e))
    salida=n.confirmar_envio(db,e.notificacion,dto.reserva_token,actor=actor(db,e)) if tipo is None else n.registrar_fallo(db,e.notificacion,dto.reserva_token,tipo,actor=actor(db,e))
    assert salida.estado==('ENVIADO' if tipo is None else 'ERROR')
    assert (salida.fecha_envio is not None)==(tipo is None)
    assert salida.intentos==1 and salida.fecha_ultimo_intento==dto.fecha_ultimo_intento
    with Session(motor_pruebas) as lector:
        actual=lector.get(NotificacionCorreo,e.notificacion)
        assert actual.reserva_token is None and actual.tipo_error==tipo
        assert actual.mensaje_error==(None if tipo is None else n.MENSAJES[tipo])


@pytest.mark.parametrize('segundos',[59,60])
def test_intervalo_exacto_y_token_anterior(db,caso,segundos):
    e=caso;uno=n.reservar(db,e.notificacion,actor=actor(db,e))
    n.registrar_fallo(db,e.notificacion,uno.reserva_token,'RECUPERABLE',actor=actor(db,e))
    e.reloj.ahora+=timedelta(seconds=segundos)
    if segundos==59:
        with pytest.raises(AppError):n.reservar(db,e.notificacion,actor=actor(db,e))
        assert fila(db,e).intentos==1
    else:
        dos=n.reservar(db,e.notificacion,actor=actor(db,e))
        assert dos.reserva_token.get_secret_value()!=uno.reserva_token.get_secret_value()
        with pytest.raises(AppError):n.confirmar_envio(db,e.notificacion,uno.reserva_token,actor=actor(db,e))
        assert fila(db,e).intentos==2


@pytest.mark.parametrize('tipo',['RECUPERABLE','PERMANENTE','INCIERTO',None])
def test_tres_intentos_y_solo_recuperables(db,caso,tipo):
    e=caso
    if tipo is None:
        actual=fila(db,e);actual.estado='ERROR';actual.intentos=1;db.commit()
    else:
        for i in range(3 if tipo=='RECUPERABLE' else 1):
            dto=n.reservar(db,e.notificacion,actor=actor(db,e))
            n.registrar_fallo(db,e.notificacion,dto.reserva_token,tipo,actor=actor(db,e))
            e.reloj.ahora+=timedelta(seconds=60)
    with pytest.raises(AppError):n.reservar(db,e.notificacion,actor=actor(db,e))
    assert fila(db,e).intentos==(3 if tipo=='RECUPERABLE' else 1)


@pytest.mark.parametrize('segundos',[119,120,121])
def test_caducidad_recuperacion_y_confirmacion_tardia(db,caso,segundos):
    e=caso;dto=n.reservar(db,e.notificacion,actor=actor(db,e));e.reloj.ahora+=timedelta(seconds=segundos)
    if segundos==119:
        with pytest.raises(AppError):n.recuperar(db,e.notificacion,actor=actor(db,e))
        assert n.confirmar_envio(db,e.notificacion,dto.reserva_token,actor=actor(db,e)).estado=='ENVIADO'
    else:
        with pytest.raises(AppError):n.confirmar_envio(db,e.notificacion,dto.reserva_token,actor=actor(db,e))
        assert fila(db,e).estado=='PROCESANDO'
        salida=n.recuperar(db,e.notificacion,actor=actor(db,e))
        assert salida.estado=='ERROR' and fila(db,e).tipo_error=='INCIERTO'
        with pytest.raises(AppError):n.confirmar_envio(db,e.notificacion,dto.reserva_token,actor=actor(db,e))
        assert fila(db,e).intentos==1 and fila(db,e).fecha_ultimo_intento==dto.fecha_ultimo_intento


@pytest.mark.parametrize('situacion',['pendiente','enviada','incierta','procesando'])
@pytest.mark.parametrize('modulo',[imc,salto])
def test_correcciones_segun_historia(db,entorno_evaluaciones,monkeypatch,situacion,modulo):
    e=entorno_evaluaciones
    monkeypatch.setattr(n,'ahora_peru',lambda:e.reloj.ahora.replace(tzinfo=timezone(timedelta(hours=-5))))
    salida=modulo.registrar(db,entrada_evaluacion(e,modulo),actor=actor(db,e))
    identificador=db.scalar(select(NotificacionCorreo.id_notificacion).where(NotificacionCorreo.id_evaluacion==salida.id_evaluacion));db.rollback()
    if situacion!='pendiente':
        dto=n.reservar(db,identificador,actor=actor(db,e))
        if situacion=='enviada':n.confirmar_envio(db,identificador,dto.reserva_token,actor=actor(db,e))
        if situacion=='incierta':n.registrar_fallo(db,identificador,dto.reserva_token,'INCIERTO',actor=actor(db,e))
    if situacion=='procesando':
        with pytest.raises(AppError) as error:modulo.corregir(db,salida.id_evaluacion,correccion_evaluacion(modulo,peso_kg='80.00'),actor=actor(db,e))
        assert error.value.code=='ENVIO_EN_PROCESO'
    else:
        modulo.corregir(db,salida.id_evaluacion,correccion_evaluacion(modulo,peso_kg='80.00'),actor=actor(db,e))
        filas=db.scalars(select(NotificacionCorreo).where(NotificacionCorreo.id_evaluacion==salida.id_evaluacion).order_by(NotificacionCorreo.id_notificacion)).all()
        assert filas[0].estado=={'pendiente':'CANCELADO','enviada':'ENVIADO','incierta':'ERROR'}[situacion]
        assert filas[1].tipo==('RESULTADO' if situacion=='pendiente' else 'CORRECCION')
        assert filas[1].correo_destino==e.correo


@pytest.mark.parametrize('situacion',['pendiente','recuperable','enviada','incierta','procesando'])
def test_cambio_correo_conserva_historia_y_otp(db,caso,situacion):
    e=caso
    if situacion!='pendiente':
        dto=n.reservar(db,e.notificacion,actor=actor(db,e))
        if situacion=='enviada':n.confirmar_envio(db,e.notificacion,dto.reserva_token,actor=actor(db,e))
        if situacion in ['recuperable','incierta']:n.registrar_fallo(db,e.notificacion,dto.reserva_token,'RECUPERABLE' if situacion=='recuperable' else 'INCIERTO',actor=actor(db,e))
    if situacion=='procesando':
        with pytest.raises(AppError) as error:trabajador_service.actualizar(db,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(db,e,'ADMINISTRADOR'))
        assert error.value.code=='ENVIO_EN_PROCESO' and db.get(Trabajador,e.trabajador).correo==e.correo
    else:
        salida=trabajador_service.actualizar(db,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(db,e,'ADMINISTRADOR'))
        assert not salida.correo_verificado and salida.fecha_verificacion_correo is None
        actual=fila(db,e)
        assert actual.correo_destino==e.correo
        assert actual.estado=={'pendiente':'CANCELADO','recuperable':'CANCELADO','enviada':'ENVIADO','incierta':'ERROR'}[situacion]
        if situacion in ['pendiente','recuperable']:
            with pytest.raises(AppError):n.reservar(db,e.notificacion,actor=actor(db,e))


@pytest.mark.parametrize('operacion',['reserva','exito','fallo','recuperar','corregir','correo'])
def test_fallo_real_auditoria_revierte_toda_unidad(db,caso,motor_pruebas,operacion):
    e=caso;dto=None
    if operacion in ['exito','fallo','recuperar']:
        dto=n.reservar(db,e.notificacion,actor=actor(db,e))
        if operacion=='recuperar':e.reloj.ahora+=timedelta(seconds=120)
    anterior=fila(db,e);estado,intentos,token=anterior.estado,anterior.intentos,anterior.reserva_token;db.rollback()
    def fallar(mapper,connection,target):target.accion=None
    event.listen(Auditoria,'before_insert',fallar)
    try:
        with pytest.raises(IntegrityError):
            if operacion=='reserva':n.reservar(db,e.notificacion,actor=actor(db,e))
            elif operacion=='exito':n.confirmar_envio(db,e.notificacion,dto.reserva_token,actor=actor(db,e))
            elif operacion=='fallo':n.registrar_fallo(db,e.notificacion,dto.reserva_token,'PERMANENTE',actor=actor(db,e))
            elif operacion=='recuperar':n.recuperar(db,e.notificacion,actor=actor(db,e))
            elif operacion=='corregir':imc.corregir(db,e.evaluacion,correccion_evaluacion(imc,peso_kg='80.00'),actor=actor(db,e))
            else:trabajador_service.actualizar(db,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(db,e,'ADMINISTRADOR'))
    finally:event.remove(Auditoria,'before_insert',fallar)
    with Session(motor_pruebas) as lector:
        actual=lector.get(NotificacionCorreo,e.notificacion)
        assert (actual.estado,actual.intentos,actual.reserva_token)==(estado,intentos,token)
        assert lector.get(Trabajador,e.trabajador).correo==e.correo
        assert lector.get(EvaluacionIMC,e.evaluacion).peso_kg==75


def test_listados_y_metrica_select_sin_serializacion_tardia(db,caso,consultas,record_testsuite_property):
    e=caso
    usuario=actor(db,e);consultas.clear()
    salida=n.listar_disponibles(db,PaginacionParams(),actor=usuario)
    assert any(x.id_notificacion==e.notificacion for x in salida)
    listado=len(consultas)
    usuario=actor(db,e);consultas.clear()
    dto=n.reservar(db,e.notificacion,actor=usuario)
    reserva=len(consultas)
    dto.model_dump_json();assert len(consultas)==reserva
    usuario=actor(db,e);consultas.clear()
    salida=n.confirmar_envio(db,e.notificacion,dto.reserva_token,actor=usuario)
    exito=len(consultas);salida.model_dump_json();assert len(consultas)==exito
    nueva=n.repository.registrar(db,NotificacionCorreo(id_evaluacion=e.evaluacion,correo_destino=e.correo,asunto='Prueba sin envío'))
    segundo_id=nueva.id_notificacion;db.commit()
    n.reservar(db,segundo_id,actor=actor(db,e));e.reloj.ahora+=timedelta(seconds=120)
    usuario=actor(db,e);consultas.clear()
    n.recuperar(db,segundo_id,actor=usuario)
    recuperacion=len(consultas)
    n.repository.registrar(db,NotificacionCorreo(id_evaluacion=e.evaluacion,correo_destino=e.correo,asunto='Prueba cancelable'));db.commit()
    usuario=actor(db,e,'ADMINISTRADOR');consultas.clear()
    trabajador_service.actualizar(db,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=usuario)
    correo=len(consultas)
    record_testsuite_property('SELECT_listado',listado);record_testsuite_property('SELECT_reserva',reserva);record_testsuite_property('SELECT_confirmacion',exito)
    record_testsuite_property('SELECT_recuperacion',recuperacion);record_testsuite_property('SELECT_cambio_correo',correo)
    print(f'Notificaciones SELECT: listado={listado}, reserva={reserva}, confirmacion={exito}, recuperacion={recuperacion}, cambio_correo={correo}; serializacion adicional=0')


@pytest.mark.parametrize('clasificacion',['ACEPTADO','RECUPERABLE','PERMANENTE','INCIERTO'])
def test_flujo_automatico_transporte_simulado_sin_sql_y_auditoria_null(db,caso,motor_pruebas,monkeypatch,clasificacion):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from aiosmtplib.errors import SMTPDataError, SMTPServerDisconnected
    from aiosmtplib.response import SMTPResponse
    from app.core.config import Settings
    from app.utils import correo, correo_resultados as c
    e=caso
    dto=n.reservar(db,e.notificacion)  # Sin identidad humana.
    assert not db.in_transaction()
    config=Settings(_env_file=None,DB_USER='sintetico',MAIL_ENABLED=True,MAIL_SERVER='smtp.example.com',
                    MAIL_FROM='nutrisalud@example.com',MAIL_USERNAME='sintetico',MAIL_PASSWORD='sintetica')
    monkeypatch.setattr(c,'get_settings',lambda:config);monkeypatch.setattr(correo,'get_settings',lambda:config)
    monkeypatch.setattr(c,'ahora_peru',lambda:e.reloj.ahora.replace(tzinfo=timezone(timedelta(hours=-5))))
    cliente=SimpleNamespace(transport=Mock(),close=Mock())
    for nombre in ['connect','login','mail','rcpt','data']:
        setattr(cliente,nombre,AsyncMock(return_value=SMTPResponse(250,'OK')))
    if clasificacion!='ACEPTADO':
        cliente.data.side_effect={'RECUPERABLE':SMTPDataError(451,'ficticio'),
            'PERMANENTE':SMTPDataError(554,'ficticio'),'INCIERTO':SMTPServerDisconnected('ficticio')}[clasificacion]
    monkeypatch.setattr(c,'SMTP',Mock(return_value=cliente))
    consultas=[]
    def prohibir_sql(*args):
        consultas.append(True)
        raise AssertionError('MySQL no puede participar durante SMTP')
    event.listen(motor_pruebas,'before_cursor_execute',prohibir_sql)
    try:
        resultado=asyncio.run(c.enviar_resultado(dto))
    finally:event.remove(motor_pruebas,'before_cursor_execute',prohibir_sql)
    assert not consultas and resultado==clasificacion and not db.in_transaction()
    salida=n.registrar_resultado_smtp(db,e.notificacion,dto.reserva_token,resultado)
    assert salida.estado==('ENVIADO' if clasificacion=='ACEPTADO' else 'ERROR')
    cliente.transport.abort.assert_called_once();cliente.data.assert_awaited_once()
    with Session(motor_pruebas) as lector:
        eventos=lector.scalars(select(Auditoria).where(Auditoria.entidad=='notificacion_correo',
            Auditoria.id_entidad==e.notificacion)).all()
        assert len(eventos)==2 and all(x.id_usuario is None and x.detalle['origen']=='AUTOMATICO' for x in eventos)
        assert dto.reserva_token.get_secret_value() not in json.dumps([x.detalle for x in eventos])


def test_recuperacion_y_listas_automaticas_sin_cuentas(db,caso,motor_pruebas):
    e=caso
    assert any(x.id_notificacion==e.notificacion for x in n.listar_disponibles(db,PaginacionParams()))
    n.reservar(db,e.notificacion);e.reloj.ahora+=timedelta(seconds=120)
    assert any(x.id_notificacion==e.notificacion for x in n.listar_vencidas(db,PaginacionParams()))
    assert n.recuperar(db,e.notificacion).estado=='ERROR'
    with Session(motor_pruebas) as lector:
        evento=lector.scalar(select(Auditoria).where(Auditoria.accion=='RECUPERAR_NOTIFICACION',Auditoria.id_entidad==e.notificacion))
        assert evento.id_usuario is None and evento.detalle['origen']=='AUTOMATICO'


@pytest.fixture(autouse=True)
def exclusion_del_caso():
    from app.utils.exclusion_notificaciones import GuardiaNotificaciones
    with GuardiaNotificaciones() as guardia:
        yield guardia
