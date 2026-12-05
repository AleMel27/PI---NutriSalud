import asyncio
from datetime import timedelta,timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock

import pytest
from aiosmtplib.response import SMTPResponse
from sqlalchemy import delete,select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session,sessionmaker

from app.core.config import Settings,get_settings
from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.notificacion_correo import NotificacionCorreo
from app.schemas._common import ahora_peru
from app.schemas.trabajador import TrabajadorUpdate
from app.services import notificacion_correo_service as n,trabajador_service,evaluacion_imc_service as imc
from app.utils import correo,correo_resultados as c
from app.utils.exclusion_notificaciones import GuardiaNotificaciones
from tests.integration.test_notificacion_correo_service import caso,actor
from tests.integration.evaluaciones_datos import entorno_evaluaciones,roles_rbac,correccion_evaluacion
from tests.soporte_exclusion import iniciar,recibir,cerrar,emisor_mysql,suspender


@pytest.fixture
def sesiones(motor_pruebas):
    return sessionmaker(bind=motor_pruebas,autoflush=False,expire_on_commit=True)


@pytest.fixture
def transporte(monkeypatch,caso):
    config=Settings(_env_file=None,DB_USER='sintetico',MAIL_ENABLED=True,MAIL_SERVER='smtp.example.com',
                    MAIL_FROM='nutrisalud@example.com',MAIL_USERNAME='sintetico',MAIL_PASSWORD='sintetica')
    for modulo in [n,c,correo]:monkeypatch.setattr(modulo,'get_settings',lambda:config)
    monkeypatch.setattr(c,'ahora_peru',lambda:caso.reloj.ahora.replace(tzinfo=timezone(timedelta(hours=-5))))
    cliente=SimpleNamespace(transport=Mock(),close=Mock())
    for nombre in ['connect','login','mail','rcpt','data']:setattr(cliente,nombre,AsyncMock(return_value=SMTPResponse(250,'OK')))
    monkeypatch.setattr(c,'SMTP',Mock(return_value=cliente))
    return cliente


def test_emision_individual_confirma_despues_de_cerrar_transporte(sesiones,caso,transporte,monkeypatch):
    original=n.registrar_resultado_smtp
    def confirmar(*args):
        transporte.transport.abort.assert_called_once();transporte.close.assert_called_once()
        return original(*args)
    monkeypatch.setattr(n,'registrar_resultado_smtp',confirmar)
    assert n.procesar_una(sesiones,caso.notificacion).estado=='ENVIADO'
    transporte.data.assert_awaited_once()
    with GuardiaNotificaciones():pass


def test_mysql_falla_tras_smtp_no_repite_y_recupera_incierto(db,sesiones,caso,transporte,monkeypatch):
    original=n.auditoria_service.registrar
    def fallar(sesion,datos):
        if datos.accion=='NOTIFICACION_ENVIADA':
            sesion.add(Auditoria(accion=None));sesion.flush()
        else:original(sesion,datos)
    with monkeypatch.context() as parche:
        parche.setattr(n.auditoria_service,'registrar',fallar)
        with pytest.raises(IntegrityError) as error:n.procesar_una(sesiones,caso.notificacion)
        assert error.value.orig.args[0]==1048
    transporte.data.assert_awaited_once()
    with sesiones() as lector:
        fila=lector.get(NotificacionCorreo,caso.notificacion)
        assert fila.estado=='PROCESANDO' and fila.intentos==1 and fila.reserva_token is not None
    caso.reloj.ahora+=timedelta(seconds=120)
    assert n.recuperar_segura(sesiones,caso.notificacion).estado=='ERROR'
    with sesiones() as lector:
        fila=lector.get(NotificacionCorreo,caso.notificacion)
        assert fila.tipo_error=='INCIERTO' and fila.reserva_token is None
    transporte.data.assert_awaited_once()


def test_cancelacion_transporte_confirma_incierto_antes_de_liberar(sesiones,caso,transporte):
    transporte.data.side_effect=asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):n.procesar_una(sesiones,caso.notificacion)
    transporte.close.assert_called_once()
    with sesiones() as lector:
        assert lector.get(NotificacionCorreo,caso.notificacion).tipo_error=='INCIERTO'
    with GuardiaNotificaciones():pass


@pytest.mark.parametrize('abrupto',[False,True])
def test_emisor_independiente_suspendido_no_permite_recuperar_ni_cambiar_privacidad(db,caso,sesiones,motor_pruebas,monkeypatch,abrupto):
    # Caducidad real2s para no esperar120s; proceso SMTP suspendido por el OS.
    config=get_settings().model_copy(update={'MAIL_RESERVATION_TIMEOUT_SECONDS':2})
    monkeypatch.setattr(n,'get_settings',lambda:config)
    monkeypatch.setattr(n,'ahora_peru',ahora_peru)
    p,canal=iniciar(emisor_mysql,caso.notificacion)
    pausado=False
    try:
        assert recibir(canal)==('SMTP_ACTIVO',)
        suspender(p);pausado=True
        assert not canal.poll(2.2)  # El proceso sigue suspendido después del TTL.
        with pytest.raises(AppError) as error:n.recuperar_segura(sesiones,caso.notificacion)
        assert error.value.code=='EMISOR_OCUPADO'
        with sesiones() as lector:
            fila=lector.get(NotificacionCorreo,caso.notificacion)
            assert fila.estado=='PROCESANDO' and fila.reserva_token is not None
            token=fila.reserva_token
        for operacion in ['correo','correccion']:
            with pytest.raises(AppError) as error:
                if operacion=='correo':trabajador_service.actualizar(db,caso.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(db,caso,'ADMINISTRADOR'))
                else:imc.corregir(db,caso.evaluacion,correccion_evaluacion(imc,peso_kg='80.00'),actor=actor(db,caso,'EVALUADOR'))
            assert error.value.code=='ENVIO_EN_PROCESO'
        if abrupto:
            p.terminate();p.join(3);pausado=False
            assert not p.is_alive()
        else:
            suspender(p,True);pausado=False
            assert recibir(canal)==('TRANSPORTE_TERMINADO',)
            assert recibir(canal)==('RESERVA_NO_VIGENTE',)
            p.join(3);assert p.exitcode==0
        assert n.recuperar_segura(sesiones,caso.notificacion).estado=='ERROR'
        with GuardiaNotificaciones():
            from pydantic import SecretStr
            with pytest.raises(AppError) as error:n.confirmar_envio(db,caso.notificacion,SecretStr(token))
            assert error.value.code=='RESERVA_NO_VIGENTE'
        assert trabajador_service.actualizar(db,caso.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(db,caso,'ADMINISTRADOR')).correo=='nuevo@example.com'
    finally:
        if pausado and p.is_alive():suspender(p,True)
        cerrar(p,canal)
        db.rollback()
        # Auditorías sintéticas creadas por otro proceso no las registra el listener del padre.
        with sesiones() as limpieza:
            limpieza.execute(delete(Auditoria).where(Auditoria.entidad=='notificacion_correo',Auditoria.id_entidad==caso.notificacion))
            limpieza.commit()


@pytest.mark.parametrize('operacion',['reserva','finalizacion','recuperacion'])
def test_primitivas_repository_no_dejan_autorizacion_smtp_reutilizable(db,caso,operacion):
    with GuardiaNotificaciones():
        dto=n.reservar(db,caso.notificacion)
        try:
            if operacion=='reserva':
                n.repository.reservar(db,caso.notificacion,reserva_token='b'*32,fecha_intento=dto.fecha_ultimo_intento,
                    reintentar_hasta=dto.fecha_ultimo_intento,max_intentos=3)
            elif operacion=='finalizacion':
                n.repository.actualizar_reserva(db,caso.notificacion,reserva_token=dto.reserva_token.get_secret_value(),
                    vigente_desde=dto.fecha_ultimo_intento-timedelta(seconds=1),estado='ERROR',fecha_envio=None,
                    mensaje_error='Prueba',tipo_error='RECUPERABLE')
            else:
                n.repository.marcar_interrumpida(db,caso.notificacion,reserva_token=dto.reserva_token.get_secret_value(),
                    hasta=dto.fecha_ultimo_intento,mensaje_error='Prueba')
            with pytest.raises(AppError):asyncio.run(c.enviar_resultado(dto))
        finally:db.rollback()
