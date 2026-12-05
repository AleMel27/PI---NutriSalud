from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, timezone
from threading import Barrier, Event

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.evaluacion import Evaluacion
from app.models.notificacion_correo import NotificacionCorreo
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.schemas.trabajador import TrabajadorUpdate
from app.services import notificacion_correo_service as n, trabajador_service, evaluacion_imc_service as imc
from tests.integration.test_notificacion_correo_service import caso, actor
from tests.integration.evaluaciones_datos import entorno_evaluaciones, roles_rbac, correccion_evaluacion


from app.utils.exclusion_notificaciones import GuardiaNotificaciones


def reservar_con_guardia(*args,**kwargs):
    with GuardiaNotificaciones():return n.reservar(*args,**kwargs)


def recuperar_con_guardia(*args,**kwargs):
    with GuardiaNotificaciones():return n.recuperar(*args,**kwargs)


def confirmar_con_guardia(*args,**kwargs):
    with GuardiaNotificaciones():return n.confirmar_envio(*args,**kwargs)


def test_dos_reservas_con_actores_y_sesiones_distintos(db,caso,datos,motor_pruebas):
    e=caso;otro=datos.usuario.id_usuario;db.rollback();barrera=Barrier(2)
    def ejecutar(identidad):
        with Session(motor_pruebas,autoflush=False,expire_on_commit=True) as sesion:
            sesion.info['clases_evaluacion']=e.clases
            usuario=sesion.get(Usuario,identidad);barrera.wait(timeout=5)
            try:reservar_con_guardia(sesion,e.notificacion,actor=usuario);return 'reservada'
            except AppError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        tareas=[pool.submit(ejecutar,x) for x in [e.actores['MEDICO_OCUPACIONAL'],otro]]
        resultados=[t.result(timeout=10) for t in tareas]
        assert resultados.count('reservada')==1
        assert next(x for x in resultados if x!='reservada') in ['RESERVA_NO_VIGENTE','EMISOR_OCUPADO']
    actual=n.repository.buscar_por_id(db,e.notificacion,bloquear=True)
    assert actual.estado=='PROCESANDO' and actual.intentos==1


@pytest.mark.parametrize('operacion',['correccion','correo'])
@pytest.mark.parametrize('primera',['reserva','mutacion'])
def test_ambos_ordenes_reserva_y_mutacion(db,caso,motor_pruebas,monkeypatch,operacion,primera):
    e=caso;adquirido,liberar,intentando=Event(),Event(),Event()
    if primera=='reserva':modulo,metodo=n.repository,'reservar'
    elif operacion=='correccion':modulo,metodo=imc.comun.repository,'actualizar'
    else:modulo,metodo=trabajador_service.verificacion_correo_repository,'cancelar_pendientes'
    original=getattr(modulo,metodo)
    def retener(*args,**kwargs):
        adquirido.set();assert liberar.wait(timeout=6)
        return original(*args,**kwargs)
    monkeypatch.setattr(modulo,metodo,retener)
    def ejecutar(tipo,segundo=False):
        with Session(motor_pruebas,autoflush=False,expire_on_commit=True) as sesion:
            sesion.info['clases_evaluacion']=e.clases
            identidad=e.actores['MEDICO_OCUPACIONAL' if tipo=='reserva' else ('EVALUADOR' if operacion=='correccion' else 'ADMINISTRADOR')]
            usuario=sesion.get(Usuario,identidad)
            if segundo:intentando.set()
            try:
                if tipo=='reserva':reservar_con_guardia(sesion,e.notificacion,actor=usuario)
                elif operacion=='correccion':imc.corregir(sesion,e.evaluacion,correccion_evaluacion(imc,peso_kg='80.00'),actor=usuario)
                else:trabajador_service.actualizar(sesion,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=usuario)
                return 'confirmado'
            except AppError as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        uno=pool.submit(ejecutar,primera)
        assert adquirido.wait(timeout=5)
        dos=pool.submit(ejecutar,'mutacion' if primera=='reserva' else 'reserva',True)
        assert intentando.wait(timeout=5)
        liberar.set()
        assert uno.result(timeout=10)=='confirmado'
        assert dos.result(timeout=10)==('ENVIO_EN_PROCESO' if primera=='reserva' else ('RESERVA_NO_VIGENTE' if operacion=='correccion' else 'DESTINATARIO_NO_VIGENTE'))
    actual=n.repository.buscar_por_id(db,e.notificacion,bloquear=True)
    assert actual.estado==('PROCESANDO' if primera=='reserva' else 'CANCELADO')


def test_snapshot_antiguo_no_omite_cancelacion_ni_cambio_correo(db,caso,motor_pruebas):
    e=caso
    viejo=db.get(NotificacionCorreo,e.notificacion);trabajador=db.get(Trabajador,e.trabajador)
    assert viejo.estado=='PENDIENTE' and trabajador.correo==e.correo
    with Session(motor_pruebas,autoflush=False,expire_on_commit=True) as sesion:
        trabajador_service.actualizar(sesion,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(sesion,e,'ADMINISTRADOR'))
    with pytest.raises(AppError) as error:reservar_con_guardia(db,e.notificacion,actor=actor(db,e))
    assert error.value.code=='DESTINATARIO_NO_VIGENTE'


def test_recuperacion_y_cambio_correo_invalida_confirmacion_tardia(db,caso,motor_pruebas,monkeypatch):
    e=caso;dto=reservar_con_guardia(db,e.notificacion,actor=actor(db,e));e.reloj.ahora+=timedelta(seconds=120)
    adquirido,liberar=Event(),Event();original=n.repository.marcar_interrumpida
    def retener(*args,**kwargs):
        adquirido.set();assert liberar.wait(timeout=6)
        return original(*args,**kwargs)
    monkeypatch.setattr(n.repository,'marcar_interrumpida',retener)
    def recuperar():
        with Session(motor_pruebas,autoflush=False,expire_on_commit=True) as sesion:
            return recuperar_con_guardia(sesion,e.notificacion,actor=actor(sesion,e)).estado
    def cambiar():
        with Session(motor_pruebas,autoflush=False,expire_on_commit=True) as sesion:
            return trabajador_service.actualizar(sesion,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(sesion,e,'ADMINISTRADOR')).correo
    with ThreadPoolExecutor(max_workers=2) as pool:
        uno=pool.submit(recuperar);assert adquirido.wait(timeout=5)
        dos=pool.submit(cambiar);liberar.set()
        assert uno.result(timeout=10)=='ERROR' and dos.result(timeout=10)=='nuevo@example.com'
    with pytest.raises(AppError):confirmar_con_guardia(db,e.notificacion,dto.reserva_token,actor=actor(db,e))
    actual=n.repository.buscar_por_id(db,e.notificacion,bloquear=True)
    assert actual.tipo_error=='INCIERTO' and actual.reserva_token is None and actual.correo_destino==e.correo


def test_expirada_sigue_bloqueando_correo_hasta_recuperacion(db,caso):
    e=caso;reservar_con_guardia(db,e.notificacion,actor=actor(db,e));e.reloj.ahora+=timedelta(seconds=121)
    with pytest.raises(AppError) as error:trabajador_service.actualizar(db,e.trabajador,TrabajadorUpdate(correo='nuevo@example.com'),actor=actor(db,e,'ADMINISTRADOR'))
    assert error.value.code=='ENVIO_EN_PROCESO'
