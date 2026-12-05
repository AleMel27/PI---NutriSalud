from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import DBAPIError,IntegrityError,InterfaceError,OperationalError,TimeoutError as PoolTimeout

from app.core.config import Settings
from app.core.exceptions import AppError
from app.workers import notificaciones as w


@pytest.fixture
def entorno(monkeypatch):
    config=Settings(_env_file=None,DB_USER='sintetico',MAIL_ENABLED=True,MAIL_SERVER='smtp.example.com',
        MAIL_FROM='nutrisalud@example.com',MAIL_USERNAME='sintetico',MAIL_PASSWORD='sintetica')
    monkeypatch.setattr(w,'get_settings',lambda:config)
    monkeypatch.setattr(w,'configurar_correo',Mock())
    activos=[]
    @contextmanager
    def sesiones():
        activos.append(True)
        try:yield object()
        finally:activos.pop()
    vencidas,disponibles,recuperar,procesar=(Mock(return_value=[]) for _ in range(4))
    for nombre,funcion in [('listar_vencidas',vencidas),('listar_disponibles',disponibles),
                           ('recuperar_segura',recuperar),('procesar_una',procesar)]:
        monkeypatch.setattr(w.service,nombre,funcion)
    return SimpleNamespace(config=config,sesiones=sesiones,activos=activos,vencidas=vencidas,
        disponibles=disponibles,recuperar=recuperar,procesar=procesar)


def fila(id):return SimpleNamespace(id_notificacion=id)


def test_deshabilitado_no_accede_a_la_cola(entorno):
    entorno.config.MAIL_ENABLED=False
    w.ejecutar(entorno.sesiones,Event())
    entorno.vencidas.assert_not_called();entorno.disponibles.assert_not_called();w.configurar_correo.assert_not_called()


def test_ciclo_vacio_cierra_sesiones(entorno):
    assert not w.ciclo(entorno.sesiones,Event())
    assert not entorno.activos


def test_recupera_primero_y_procesa_secuencial_sin_sesion_abierta(entorno):
    entorno.vencidas.return_value=[fila(1)];entorno.disponibles.return_value=[fila(2),fila(3)]
    orden=[]
    def operar(*args):
        assert not entorno.activos
        orden.append(args[1])
    entorno.recuperar.side_effect=operar;entorno.procesar.side_effect=operar
    assert w.ciclo(entorno.sesiones,Event()) and orden==[1,2,3]


@pytest.mark.parametrize('codigo',sorted(w._CANDIDATO_CAMBIADO))
def test_candidato_rechazado_no_impide_otro_y_exige_espera(entorno,codigo,caplog):
    entorno.disponibles.return_value=[fila(1),fila(2)]
    entorno.procesar.side_effect=[AppError(409,'dato clinico secreto',codigo),None]
    assert not w.ciclo(entorno.sesiones,Event())
    assert entorno.procesar.call_count==2 and 'secreto' not in caplog.text


@pytest.mark.parametrize('fase',['antes','recuperacion','procesamiento'])
def test_cierre_no_inicia_operaciones_nuevas(entorno,fase):
    detener=Event();entorno.vencidas.return_value=[fila(1),fila(2)];entorno.disponibles.return_value=[fila(3),fila(4)]
    if fase=='antes':detener.set()
    elif fase=='recuperacion':entorno.recuperar.side_effect=lambda *args:detener.set()
    else:
        entorno.vencidas.return_value=[]
        entorno.procesar.side_effect=lambda *args:detener.set()
    assert not w.ciclo(entorno.sesiones,detener)
    assert entorno.recuperar.call_count==(1 if fase=='recuperacion' else 0)
    assert entorno.procesar.call_count==(1 if fase=='procesamiento' else 0)


class Parada(Event):
    def __init__(self,al_esperar=None):super().__init__();self.esperas=[];self.al_esperar=al_esperar
    def wait(self,tiempo=None):
        self.esperas.append(tiempo)
        if self.al_esperar:self.al_esperar()
        self.set()
        return True


def test_cola_vacia_espera_interrumpible_sin_sesion(entorno):
    parada=Parada()
    def comprobar():assert not entorno.activos
    parada.al_esperar=comprobar
    w.ejecutar(entorno.sesiones,parada)
    assert parada.esperas==[5] and entorno.vencidas.call_count==1


def test_progreso_continua_sin_esperar(entorno):
    entorno.disponibles.side_effect=[[fila(1)],[fila(2)]]
    parada=Event()
    def operar(*args):
        if args[1]==2:parada.set()
    entorno.procesar.side_effect=operar
    w.ejecutar(entorno.sesiones,parada)
    assert entorno.disponibles.call_count==2


@pytest.mark.parametrize('error',[
    AppError(409,'secreto','EMISOR_OCUPADO'),
    OperationalError('sql privado',{},Exception(1205,'secreto')),
    OperationalError('sql privado',{},Exception(2013,'secreto')),
    InterfaceError('sql privado',{},Exception(2006,'secreto')),
    DBAPIError('sql privado',{},Exception('secreto'),connection_invalidated=True),
    PoolTimeout('secreto'),
])
def test_contencion_y_mysql_recuperable_siempre_esperan(entorno,error,caplog):
    entorno.vencidas.side_effect=error
    parada=Parada();w.ejecutar(entorno.sesiones,parada)
    assert parada.esperas==[5] and entorno.vencidas.call_count==1 and not entorno.activos
    assert 'secreto' not in caplog.text and 'sql privado' not in caplog.text


@pytest.mark.parametrize('error',[
    AppError(503,'secreto','EXCLUSION_NO_DISPONIBLE'),
    AppError(503,'secreto','CORREO_NO_DISPONIBLE'),
    OperationalError('sql privado',{},Exception(1054,'secreto')),
    OperationalError('sql privado',{},Exception('1205','secreto')),
    OperationalError('sql privado',{},Exception()),
    IntegrityError('sql privado',{},Exception(1048,'secreto')),
    RuntimeError('secreto'),
])
def test_fallos_no_recuperables_se_propagan_y_no_continuan(entorno,error):
    entorno.vencidas.side_effect=error
    parada=Parada()
    with pytest.raises(type(error)):w.ejecutar(entorno.sesiones,parada)
    assert not parada.esperas and entorno.vencidas.call_count==1 and not entorno.activos


@pytest.mark.parametrize('timeout,reserva',[(30,35),(30,34)])
def test_presupuesto_global_invalido_no_consulta(entorno,timeout,reserva):
    entorno.config.MAIL_SEND_TIMEOUT_SECONDS=timeout;entorno.config.MAIL_RESERVATION_TIMEOUT_SECONDS=reserva
    with pytest.raises(AppError) as error:w.ejecutar(entorno.sesiones,Event())
    assert error.value.code=='CONFIGURACION_WORKER_INVALIDA'
    entorno.vencidas.assert_not_called()


def test_keyboardinterrupt_detiene_sin_siguiente_envio(entorno):
    entorno.disponibles.return_value=[fila(1),fila(2)]
    entorno.procesar.side_effect=KeyboardInterrupt
    parada=Event();w.ejecutar(entorno.sesiones,parada)
    assert parada.is_set() and entorno.procesar.call_count==1


@pytest.fixture
def principal(entorno,monkeypatch):
    manejadores={};anteriores={};restaurados=[]
    def registrar(numero,funcion):
        if callable(funcion):manejadores[numero]=funcion;anteriores[numero]=object();return anteriores[numero]
        restaurados.append(numero)
    monkeypatch.setattr(w.signal,'signal',registrar)
    motor=object();crear=Mock(return_value=motor);cerrar=Mock()
    monkeypatch.setattr(w,'get_engine',crear);monkeypatch.setattr(w,'dispose_engine',cerrar)
    return SimpleNamespace(manejadores=manejadores,anteriores=anteriores,restaurados=restaurados,crear=crear,cerrar=cerrar)


def test_main_deshabilitado_no_crea_motor_ni_senales(entorno,principal):
    entorno.config.MAIL_ENABLED=False
    assert w.main()==0
    principal.crear.assert_not_called();principal.cerrar.assert_not_called();assert not principal.manejadores


def test_main_senales_solo_solicitan_cierre_y_restauran(entorno,principal,monkeypatch):
    def ejecutar(sesiones,parada):
        assert not parada.is_set()
        for manejador in principal.manejadores.values():manejador(None,None)
        assert parada.is_set()
    monkeypatch.setattr(w,'ejecutar',ejecutar)
    assert w.main()==0
    assert set(principal.restaurados)==set(principal.manejadores)
    principal.cerrar.assert_called_once()


@pytest.mark.parametrize('error',[RuntimeError('secreto'),KeyboardInterrupt()])
def test_main_falla_detenido_o_cierra_por_interrupcion(entorno,principal,monkeypatch,error,caplog):
    monkeypatch.setattr(w,'ejecutar',Mock(side_effect=error))
    assert w.main()==(0 if isinstance(error,KeyboardInterrupt) else 1)
    principal.cerrar.assert_called_once();assert 'secreto' not in caplog.text


def test_main_configuracion_invalida_no_expone_detalles(principal,monkeypatch,caplog):
    monkeypatch.setattr(w,'get_settings',Mock(side_effect=ValueError('secreto smtp persona@example.com')))
    assert w.main()==1
    assert 'secreto' not in caplog.text and 'persona@' not in caplog.text
    principal.crear.assert_not_called()


def test_fallo_restaurando_senal_no_impide_liberar_motor(entorno,principal,monkeypatch):
    def registrar(numero,funcion):
        if not callable(funcion):raise ValueError('secreto')
        return None
    monkeypatch.setattr(w.signal,'signal',registrar);monkeypatch.setattr(w,'ejecutar',Mock())
    assert w.main()==1;principal.cerrar.assert_called_once()


def test_fallo_dispose_no_se_oculta(entorno,principal,monkeypatch,caplog):
    monkeypatch.setattr(w,'ejecutar',Mock());principal.cerrar.side_effect=RuntimeError('secreto')
    assert w.main()==1 and 'secreto' not in caplog.text


def test_ciclo_directo_deshabilitado_no_consulta(entorno):
    entorno.config.MAIL_ENABLED=False
    assert not w.ciclo(entorno.sesiones,Event())
    entorno.vencidas.assert_not_called()


def test_fallo_guardia_durante_operacion_no_se_omite(entorno):
    entorno.disponibles.return_value=[fila(1),fila(2)]
    entorno.procesar.side_effect=AppError(503,'secreto','EXCLUSION_NO_DISPONIBLE')
    with pytest.raises(AppError):w.ejecutar(entorno.sesiones,Parada())
    assert entorno.procesar.call_count==1


def test_deshabilitar_durante_operacion_evitar_siguiente(entorno):
    entorno.disponibles.return_value=[fila(1),fila(2)]
    entorno.procesar.side_effect=lambda *args:setattr(entorno.config,'MAIL_ENABLED',False)
    w.ejecutar(entorno.sesiones,Parada())
    assert entorno.procesar.call_count==1


def test_cierre_real_durante_espera_despierta_worker(entorno):
    from concurrent.futures import ThreadPoolExecutor
    esperando=Event()
    class Detener(Event):
        def wait(self,tiempo=None):
            assert not entorno.activos
            esperando.set()
            return super().wait(tiempo)
    detener=Detener()
    with ThreadPoolExecutor(max_workers=1) as pool:
        tarea=pool.submit(w.ejecutar,entorno.sesiones,detener)
        try:assert esperando.wait(2)
        finally:detener.set()
        tarea.result(timeout=2)


def test_comando_real_deshabilitado_termina_limpiamente():
    import os,subprocess,sys
    from app.core.config import BACKEND_ROOT
    resultado=subprocess.run([sys.executable,'-B','-m','app.workers.notificaciones'],cwd=BACKEND_ROOT,
        env=dict(os.environ,MAIL_ENABLED='False'),capture_output=True,timeout=15)
    assert resultado.returncode==0 and b'Correo deshabilitado' in resultado.stderr
