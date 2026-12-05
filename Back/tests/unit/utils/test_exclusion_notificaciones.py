import asyncio
from concurrent.futures import ThreadPoolExecutor
import errno
import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.exceptions import AppError
from app.utils import exclusion_notificaciones as e
from tests.soporte_exclusion import iniciar, recibir, cerrar, propietario, probar


@pytest.fixture
def ruta(monkeypatch,tmp_path):
    archivo=tmp_path/'notificaciones.lock'
    monkeypatch.setattr(e,'RUTA_BLOQUEO',archivo)
    yield archivo
    assert not e._abiertas


def test_ruta_absoluta_independiente_cwd(monkeypatch,tmp_path):
    original=e.RUTA_BLOQUEO
    monkeypatch.chdir(tmp_path)
    assert e.RUTA_BLOQUEO==original and original.is_absolute()


def test_adquirir_liberar_reusar_sin_borrar(ruta):
    with e.GuardiaNotificaciones() as g:
        assert e.exigir_guardia() is g and not os.get_inheritable(g._fd)
        identidad=os.fstat(g._fd).st_ino
        with pytest.raises(AppError) as error:
            with e.GuardiaNotificaciones():pass
        assert error.value.code=='EMISOR_OCUPADO'
        p,canal=iniciar(probar,str(ruta))
        try:assert recibir(canal)=='EMISOR_OCUPADO'
        finally:cerrar(p,canal)
    with pytest.raises(AppError):e.exigir_guardia()
    with e.GuardiaNotificaciones() as segundo:assert os.fstat(segundo._fd).st_ino==identidad
    assert ruta.exists()


@pytest.mark.parametrize('abrupto',[False,True])
def test_procesos_independientes_liberacion_y_terminacion(ruta,tmp_path,abrupto):
    p,c=iniciar(propietario,str(ruta),str(tmp_path))
    try:
        assert recibir(c)==('ADQUIRIDO',False)
        otro,canal=iniciar(probar,str(ruta))
        try:assert recibir(canal)=='EMISOR_OCUPADO'
        finally:cerrar(otro,canal)
        if abrupto:p.terminate();p.join(3);assert not p.is_alive()
        else:c.send('SALIR');assert recibir(c)==('LIBERADO',)
        otro,canal=iniciar(probar,str(ruta))
        try:assert recibir(canal)=='ADQUIRIDO'
        finally:cerrar(otro,canal)
    finally:cerrar(p,c)


@pytest.mark.parametrize('paso',['open','set_inheritable','fstat','bloquear'])
def test_fallo_adquisicion_cierra_descriptor_y_sanea(ruta,monkeypatch,paso):
    def fallar(*args,**kwargs):raise OSError(errno.EIO,'detalle privado')
    with monkeypatch.context() as parche:
        parche.setattr(e if paso=='bloquear' else e.os,'_bloquear' if paso=='bloquear' else paso,fallar)
        with pytest.raises(AppError) as error:
            with e.GuardiaNotificaciones():pass
        assert error.value.code=='EXCLUSION_NO_DISPONIBLE' and 'privado' not in str(error.value)
    with e.GuardiaNotificaciones():pass


def test_fallo_liberacion_retiene_guardia_hasta_cierre_efectivo(ruta,monkeypatch):
    g=e.GuardiaNotificaciones();g.__enter__()
    def fallar(fd):raise OSError(errno.EIO,'detalle privado')
    with monkeypatch.context() as parche:
        parche.setattr(e.os,'close',fallar)
        with pytest.raises(AppError):g.__exit__(None,None,None)
        assert g in e._abiertas and g._fd is not None
    with pytest.raises(AppError):
        with e.GuardiaNotificaciones():pass
    g.liberar()
    with e.GuardiaNotificaciones():pass


def test_no_liberar_con_transporte_activo_y_ninguna_tarea_posterior(ruta):
    async def ejecutar():
        g=e.GuardiaNotificaciones();g.__enter__();reserva=object();g.vincular_reserva(reserva)
        inicio,fin=asyncio.Event(),asyncio.Event()
        async def emitir():
            with g.transporte(reserva):
                inicio.set();await fin.wait()
        tarea=asyncio.create_task(emitir());await asyncio.wait_for(inicio.wait(),1)
        try:
            with pytest.raises(AppError):g.__exit__(None,None,None)
            with pytest.raises(AppError):
                with e.GuardiaNotificaciones():pass
        finally:
            fin.set();await tarea;g.liberar()
        assert tarea.done() and not g._transportes
    asyncio.run(ejecutar())
    with e.GuardiaNotificaciones():pass


def test_snapshot_fuera_de_su_guardia_y_segundo_envio_rechazados(ruta):
    reserva=object()
    async def emitir(g):
        with g.transporte(reserva):e.exigir_transporte()
    with e.GuardiaNotificaciones() as g:
        g.vincular_reserva(reserva);asyncio.run(emitir(g))
        with pytest.raises(AppError):asyncio.run(emitir(g))
    with e.GuardiaNotificaciones() as nuevo:
        with pytest.raises(AppError):asyncio.run(emitir(nuevo))


def test_contexto_copiado_no_autoriza_otro_hilo(ruta):
    from contextvars import copy_context
    with e.GuardiaNotificaciones():
        contexto=copy_context()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with pytest.raises(AppError):pool.submit(contexto.run,e.exigir_guardia).result(timeout=2)


def test_descriptor_cerrado_o_heredable_falla_seguro(ruta,monkeypatch):
    with e.GuardiaNotificaciones() as g:
        with monkeypatch.context() as parche:
            parche.setattr(e.os,'get_inheritable',lambda fd:True)
            with pytest.raises(AppError):e.exigir_guardia()
        with monkeypatch.context() as parche:
            parche.setattr(e.os,'fstat',Mock(side_effect=OSError('privado')))
            with pytest.raises(AppError):e.exigir_guardia()


def test_sin_guardia_no_hay_vias_publicas_de_reserva_recuperacion_o_transporte(ruta):
    from app.services import notificacion_correo_service as n
    from app.repositories import notificacion_correo_repository as r
    from app.utils import correo_resultados as c
    db=Mock()
    for funcion in [n.reservar,n.recuperar]:
        with pytest.raises(AppError):funcion(db,1)
    with pytest.raises(AppError):r.reservar(db,1,reserva_token='a'*32,fecha_intento=None,reintentar_hasta=None,max_intentos=3)
    with pytest.raises(AppError):r.marcar_interrumpida(db,1,reserva_token='a'*32,hasta=None,mensaje_error='ficticio')
    with pytest.raises(AppError):asyncio.run(c.enviar_resultado(object()))
    with pytest.raises(AppError):asyncio.run(c._enviar_resultado('', '',None,None,None))
    db.execute.assert_not_called()


def test_emision_individual_deshabilitada_no_reserva(ruta):
    from app.services import notificacion_correo_service as n
    sesiones=Mock()
    with pytest.raises(AppError) as error:n.procesar_una(sesiones,1)
    assert error.value.code=='CORREO_NO_DISPONIBLE'
    sesiones.assert_not_called()


def test_fallo_abort_smtp_retiene_lock_hasta_terminacion(ruta):
    from tests.soporte_exclusion import cierre_incierto
    p,canal=iniciar(cierre_incierto,str(ruta))
    try:
        assert recibir(canal)==('RETENIDO',True,True)
        otro,respuesta=iniciar(probar,str(ruta))
        try:assert recibir(respuesta)=='EMISOR_OCUPADO'
        finally:cerrar(otro,respuesta)
        canal.send('SALIR');p.join(3);assert p.exitcode==0
        with e.GuardiaNotificaciones():pass
    finally:cerrar(p,canal)


def test_objeto_no_reentrante_ni_transferible(ruta):
    with e.GuardiaNotificaciones() as g:
        with pytest.raises(AppError):g.__enter__()
    g=e.GuardiaNotificaciones()
    with ThreadPoolExecutor(max_workers=1) as pool:
        with pytest.raises(AppError):pool.submit(g.__enter__).result(timeout=2)


def test_funcion_privada_no_inicia_smtp_sin_tarea_autorizada(ruta):
    from app.utils import correo_resultados as c
    with e.GuardiaNotificaciones():
        with pytest.raises(AppError):asyncio.run(c._enviar_resultado('', '',None,None,None))
