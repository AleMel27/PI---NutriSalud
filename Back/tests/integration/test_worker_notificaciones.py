from datetime import timedelta
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy import delete,select,event
from sqlalchemy.orm import Session,with_loader_criteria
from app.models.evaluacion import Evaluacion
from sqlalchemy.exc import IntegrityError,OperationalError

from app.models.auditoria import Auditoria
from app.models.notificacion_correo import NotificacionCorreo
from app.services import notificacion_correo_service as n,evaluacion_imc_service as imc
from app.utils.exclusion_notificaciones import GuardiaNotificaciones
from app.workers import notificaciones as w
from tests.integration.test_exclusion_notificaciones import sesiones,transporte
from tests.integration.test_notificacion_correo_service import caso,actor
from tests.integration.evaluaciones_datos import entorno_evaluaciones,roles_rbac,entrada_evaluacion
from tests.soporte_exclusion import iniciar,recibir,cerrar
from tests.soporte_worker import ejecutar_worker


@pytest.fixture
def entorno(caso,transporte,monkeypatch,motor_pruebas):
    monkeypatch.setattr(w,'get_settings',n.get_settings)
    propias=select(Evaluacion.id_evaluacion).where(Evaluacion.id_trabajador==caso.trabajador)
    def acotar(contexto):
        if contexto.is_select and contexto.session.get_bind() is motor_pruebas:
            contexto.statement=contexto.statement.options(with_loader_criteria(NotificacionCorreo,
                NotificacionCorreo.id_evaluacion.in_(propias)))
    event.listen(Session,'do_orm_execute',acotar)
    try:yield caso
    finally:event.remove(Session,'do_orm_execute',acotar)


class Parada(Event):
    def __init__(self,al_esperar=None):super().__init__();self.esperas=[];self.al_esperar=al_esperar
    def wait(self,tiempo=None):
        self.esperas.append(tiempo)
        if self.al_esperar:self.al_esperar()
        self.set()
        return True


def adicionales(db,e,cantidad):
    ids=[e.notificacion]
    for _ in range(cantidad):
        salida=imc.registrar(db,entrada_evaluacion(e,imc),actor=actor(db,e,'EVALUADOR'))
        ids.append(db.scalar(select(NotificacionCorreo.id_notificacion).where(NotificacionCorreo.id_evaluacion==salida.id_evaluacion)))
        db.rollback()
    return ids


def test_varias_notificaciones_secuenciales_y_espera_sin_conexiones(db,sesiones,entorno,transporte,motor_pruebas):
    ids=adicionales(db,entorno,2)
    async def enviar(*args):
        assert motor_pruebas.pool.checkedout()==0
        from aiosmtplib.response import SMTPResponse
        return SMTPResponse(250,'OK')
    transporte.data.side_effect=enviar
    parada=Parada(lambda:None)
    def comprobar():assert motor_pruebas.pool.checkedout()==0
    parada.al_esperar=comprobar
    w.ejecutar(sesiones,parada)
    assert transporte.data.await_count==3 and parada.esperas==[5]
    with sesiones() as lector:
        filas=lector.scalars(select(NotificacionCorreo).where(NotificacionCorreo.id_notificacion.in_(ids))).all()
        assert all(x.estado=='ENVIADO' and x.intentos==1 for x in filas)


def test_cierre_durante_smtp_finaliza_actual_sin_iniciar_siguiente(db,sesiones,entorno,transporte):
    ids=adicionales(db,entorno,1);detener=Event()
    async def enviar(*args):
        detener.set()
        from aiosmtplib.response import SMTPResponse
        return SMTPResponse(250,'OK')
    transporte.data.side_effect=enviar
    w.ejecutar(sesiones,detener)
    assert transporte.data.await_count==1
    with sesiones() as lector:
        assert lector.get(NotificacionCorreo,ids[0]).estado=='ENVIADO'
        assert lector.get(NotificacionCorreo,ids[1]).estado=='PENDIENTE'
        assert lector.get(NotificacionCorreo,ids[1]).intentos==0


@pytest.mark.parametrize('segundos',[59,60])
def test_worker_respeta_intervalo_recuperable(sesiones,entorno,transporte,segundos):
    with GuardiaNotificaciones():
        with sesiones() as db:
            dto=n.reservar(db,entorno.notificacion)
            n.registrar_fallo(db,entorno.notificacion,dto.reserva_token,'RECUPERABLE')
    entorno.reloj.ahora+=timedelta(seconds=segundos)
    w.ejecutar(sesiones,Parada())
    assert transporte.data.await_count==(1 if segundos==60 else 0)


@pytest.mark.parametrize('tipo',[None,'PERMANENTE','INCIERTO'])
def test_worker_no_reenvia_error_no_recuperable(sesiones,entorno,transporte,tipo):
    with sesiones() as db:
        fila=db.get(NotificacionCorreo,entorno.notificacion)
        fila.estado='ERROR';fila.intentos=1;fila.tipo_error=tipo;fila.fecha_ultimo_intento=entorno.reloj.ahora-timedelta(seconds=300)
        db.commit()
    w.ejecutar(sesiones,Parada())
    transporte.data.assert_not_awaited()


def test_worker_recupera_abandonada_como_incierta_sin_enviar(sesiones,entorno,transporte):
    with GuardiaNotificaciones():
        with sesiones() as db:n.reservar(db,entorno.notificacion)
    entorno.reloj.ahora+=timedelta(seconds=120)
    w.ejecutar(sesiones,Parada())
    transporte.data.assert_not_awaited()
    with sesiones() as lector:
        fila=lector.get(NotificacionCorreo,entorno.notificacion)
        assert fila.estado=='ERROR' and fila.tipo_error=='INCIERTO' and fila.reserva_token is None


def test_worker_confirmacion_falla_y_reserva_queda_para_recuperar(sesiones,entorno,transporte,monkeypatch,caplog):
    original=n.auditoria_service.registrar
    def fallar(db,datos):
        if datos.accion=='NOTIFICACION_ENVIADA':
            db.add(Auditoria(accion=None));db.flush()
        else:original(db,datos)
    with monkeypatch.context() as parche:
        parche.setattr(n.auditoria_service,'registrar',fallar)
        with pytest.raises(IntegrityError):w.ejecutar(sesiones,Parada())
    transporte.data.assert_awaited_once()
    with sesiones() as lector:assert lector.get(NotificacionCorreo,entorno.notificacion).estado=='PROCESANDO'
    entorno.reloj.ahora+=timedelta(seconds=120)
    w.ejecutar(sesiones,Parada())
    transporte.data.assert_awaited_once()
    assert entorno.correo not in caplog.text


def test_worker_mysql_temporal_cierra_session_antes_de_esperar(sesiones,entorno,transporte,motor_pruebas):
    def fallar(*args):raise OperationalError('sql secreto',{},Exception(2013,'secreto'))
    event.listen(motor_pruebas,'before_cursor_execute',fallar)
    parada=Parada()
    def comprobar():assert motor_pruebas.pool.checkedout()==0
    parada.al_esperar=comprobar
    try:w.ejecutar(sesiones,parada)
    finally:event.remove(motor_pruebas,'before_cursor_execute',fallar)
    assert parada.esperas==[5]
    transporte.data.assert_not_awaited()


def test_worker_destinatario_rechazado_no_spin_y_logs_privados(sesiones,entorno,transporte,caplog):
    from app.models.trabajador import Trabajador
    with sesiones() as db:
        fila=db.get(Trabajador,entorno.trabajador);fila.correo_verificado=False;fila.fecha_verificacion_correo=None;db.commit()
    parada=Parada();w.ejecutar(sesiones,parada)
    assert parada.esperas==[5] and entorno.correo not in caplog.text
    transporte.data.assert_not_awaited()


def test_dos_workers_reales_no_envian_simultaneamente(db,caso,sesiones,motor_pruebas):
    import multiprocessing
    from time import monotonic
    from multiprocessing.connection import wait
    ids=adicionales(db,caso,2)
    ctx=multiprocessing.get_context('spawn')
    detener,liberar=ctx.Event(),ctx.Event();activos,maximo=ctx.Value('i',0),ctx.Value('i',0)
    procesos=[]
    try:
        primero,uno=iniciar(ejecutar_worker,ids,detener,liberar,activos,maximo);procesos.append((primero,uno))
        assert recibir(uno)==('SMTP',)
        segundo,dos=iniciar(ejecutar_worker,ids,detener,liberar,activos,maximo);procesos.append((segundo,dos))
        assert recibir(dos)==('CONTENCION',)
        assert activos.value==1
        liberar.set();confirmadas=0;limite=monotonic()+12
        while confirmadas<3:
            assert monotonic()<limite
            listos=wait([canal for proceso,canal in procesos],timeout=min(8,max(0,limite-monotonic())))
            assert listos
            for canal in listos:
                mensaje=recibir(canal)
                assert mensaje[0] in ['SMTP','CONTENCION','CONFIRMADO']
                confirmadas+=mensaje[0]=='CONFIRMADO'
        detener.set()
        for proceso,canal in procesos:
            while True:
                assert monotonic()<limite
                mensaje=recibir(canal)
                if mensaje[0]=='SALIDA':assert mensaje[1]==0;break
                assert mensaje[0]=='CONTENCION'
        assert maximo.value==1 and activos.value==0
        with sesiones() as lector:
            filas=lector.scalars(select(NotificacionCorreo).where(NotificacionCorreo.id_notificacion.in_(ids))).all()
            assert len(filas)==3 and all(x.estado=='ENVIADO' and x.intentos==1 for x in filas)
    finally:
        detener.set();liberar.set()
        for proceso,canal in procesos:cerrar(proceso,canal)
        db.rollback()
        with sesiones() as limpieza:
            limpieza.execute(delete(Auditoria).where(Auditoria.entidad=='notificacion_correo',Auditoria.id_entidad.in_(ids)))
            limpieza.commit()
