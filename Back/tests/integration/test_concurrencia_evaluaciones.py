from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Event
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.notificacion_correo import NotificacionCorreo
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import empresa_repository, usuario_repository
from app.schemas.autorizacion_salto_vertical import AutorizacionSaltoVerticalCreate
from app.schemas.trabajador import TrabajadorUpdate
from app.schemas.usuario import UsuarioUpdate
from app.services import evaluacion_imc_service as imc, evaluacion_salto_vertical_service as salto
from app.services import autorizacion_salto_vertical_service as medico, trabajador_service, empresa_service, usuario_service
from tests.integration.evaluaciones_datos import entorno_evaluaciones, roles_rbac, entrada_evaluacion, correccion_evaluacion


def ejecutar_ordenado(operar, orden):
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        uno = ejecutor.submit(operar, 0)
        try:
            assert orden.primero.wait(timeout=5)
            dos = ejecutor.submit(operar, 1)
            assert orden.segundo.wait(timeout=5)
        finally:
            orden.liberar.set()
        return uno.result(timeout=15), dos.result(timeout=15)


@pytest.fixture
def orden_empresa(monkeypatch):
    orden = SimpleNamespace(primero=Event(), segundo=Event(), liberar=Event())
    original = empresa_repository.buscar_por_id
    def bloquear(session, identifier, **kwargs):
        if kwargs.get('bloquear') and session.info.get('turno') == 1:
            orden.segundo.set()
        resultado = original(session, identifier, **kwargs)
        if kwargs.get('bloquear') and session.info.get('turno') == 0:
            orden.primero.set()
            assert orden.liberar.wait(timeout=5)
        return resultado
    monkeypatch.setattr(empresa_repository, 'buscar_por_id', bloquear)
    return orden


@pytest.mark.parametrize('primera', ['salto', 'restriccion'])
def test_salto_y_restriccion_medica_real_respetan_orden(db, entorno_evaluaciones, motor_pruebas, orden_empresa, primera):
    e = entorno_evaluaciones
    operaciones = [primera, 'restriccion' if primera == 'salto' else 'salto']
    def operar(numero):
        with Session(motor_pruebas, info={'clases_evaluacion': e.clases, 'turno': numero}, autoflush=False, expire_on_commit=True) as session:
            op = operaciones[numero]
            actor = session.get(Usuario, e.actores['EVALUADOR' if op == 'salto' else 'MEDICO_OCUPACIONAL'])
            precargado = session.get(Trabajador, e.trabajador)
            assert precargado.activo
            if op == 'restriccion':
                medico.registrar(session, AutorizacionSaltoVerticalCreate(id_trabajador=e.trabajador, estado='NO_AUTORIZADO',
                    observacion='Restricción sintética concurrente'), actor=actor)
                return 'restringido'
            try:
                return salto.registrar(session, entrada_evaluacion(e, salto), actor=actor).id_autorizacion
            except AppError as error:
                assert error.code == 'SALTO_NO_AUTORIZADO' and not session.in_transaction()
                return error.code
    resultados = ejecutar_ordenado(operar, orden_empresa)
    assert resultados == ((e.decision, 'restringido') if primera == 'salto' else ('restringido', 'SALTO_NO_AUTORIZADO'))
    with Session(motor_pruebas) as lector:
        filas = lector.scalars(select(EvaluacionSaltoVertical).join(Evaluacion).where(Evaluacion.id_trabajador == e.trabajador)).all()
        assert len(filas) == (1 if primera == 'salto' else 0)
        if filas: assert filas[0].id_autorizacion == e.decision


@pytest.mark.parametrize('vencer', [False, True])
def test_salto_esperando_bloqueo_revalida_vencimiento_exacto(db, entorno_evaluaciones, motor_pruebas, monkeypatch, vencer):
    e = entorno_evaluaciones
    vence = e.reloj.ahora + timedelta(seconds=1)
    db.get(AutorizacionSaltoVertical, e.decision).fecha_vencimiento = vence
    db.commit()
    intentando = Event()
    original = empresa_repository.buscar_por_id
    def bloquear(session, identifier, **kwargs):
        if kwargs.get('bloquear') and session.info.get('espera_expiracion'):
            intentando.set()
        return original(session, identifier, **kwargs)
    monkeypatch.setattr(empresa_repository, 'buscar_por_id', bloquear)
    def registrar():
        with Session(motor_pruebas, info={'clases_evaluacion': e.clases, 'espera_expiracion': True}, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, e.actores['EVALUADOR'])
            session.get(Trabajador, e.trabajador)
            try:
                return salto.registrar(session, entrada_evaluacion(e, salto), actor=actor).id_autorizacion
            except AppError as error:
                assert error.code == 'AUTORIZACION_VENCIDA' and not session.in_transaction()
                return error.code
    with Session(motor_pruebas) as titular:
        original(titular, e.empresa, bloquear=True)
        with ThreadPoolExecutor(max_workers=1) as ejecutor:
            futuro = ejecutor.submit(registrar)
            try:
                assert intentando.wait(timeout=5)
                if vencer: e.reloj.ahora = vence
            finally:
                titular.rollback()
            assert futuro.result(timeout=15) == ('AUTORIZACION_VENCIDA' if vencer else e.decision)
    with Session(motor_pruebas) as lector:
        assert lector.scalar(select(func.count()).select_from(Evaluacion).where(Evaluacion.id_trabajador == e.trabajador)) == (0 if vencer else 1)


@pytest.mark.parametrize('recurso,codigo', [('trabajador', 'TRABAJADOR_INACTIVO'), ('empresa', 'EMPRESA_INACTIVA'),
    ('correo', 'CORREO_NO_VERIFICADO')])
@pytest.mark.parametrize('primera', ['registro', 'cambio'])
def test_registro_y_cambios_concurrentes_releen_estado_actual(db, entorno_evaluaciones, motor_pruebas, orden_empresa, recurso, codigo, primera):
    e = entorno_evaluaciones
    operaciones = [primera, 'cambio' if primera == 'registro' else 'registro']
    def operar(numero):
        with Session(motor_pruebas, info={'clases_evaluacion': e.clases, 'turno': numero}, autoflush=False, expire_on_commit=True) as session:
            op = operaciones[numero]
            actor = session.get(Usuario, e.actores['EVALUADOR' if op == 'registro' else 'ADMINISTRADOR'])
            viejo = session.get(Trabajador, e.trabajador)
            assert viejo.correo_verificado
            if op == 'cambio':
                if recurso == 'empresa': empresa_service.desactivar(session, e.empresa, actor=actor)
                elif recurso == 'trabajador': trabajador_service.desactivar(session, e.trabajador, actor=actor)
                else: trabajador_service.actualizar(session, e.trabajador, TrabajadorUpdate(correo='nuevo-evaluacion@example.com'), actor=actor)
                return 'modificado'
            try:
                imc.registrar(session, entrada_evaluacion(e, imc), actor=actor)
                return 'registrado'
            except AppError as error:
                assert error.code == codigo and not session.in_transaction()
                return error.code
    resultados = ejecutar_ordenado(operar, orden_empresa)
    assert resultados == (('registrado', 'modificado') if primera == 'registro' else ('modificado', codigo))
    with Session(motor_pruebas) as lector:
        filas = lector.scalars(select(Evaluacion).where(Evaluacion.id_trabajador == e.trabajador)).all()
        assert len(filas) == (1 if primera == 'registro' else 0)
        if filas:
            noti = lector.scalar(select(NotificacionCorreo).where(NotificacionCorreo.id_evaluacion == filas[0].id_evaluacion))
            assert noti.correo_destino == e.correo and noti.estado == ('CANCELADO' if recurso == 'correo' else 'PENDIENTE')
        if recurso == 'correo': assert not lector.get(Trabajador, e.trabajador).correo_verificado


@pytest.mark.parametrize('modulo', [imc, salto])
def test_correcciones_simultaneas_conservan_omitidos_y_generan_historial(db, entorno_evaluaciones, motor_pruebas, orden_empresa, modulo):
    e = entorno_evaluaciones
    salida = modulo.registrar(db, entrada_evaluacion(e, modulo), actor=db.get(Usuario, e.actores['EVALUADOR']))
    def operar(numero):
        with Session(motor_pruebas, info={'clases_evaluacion': e.clases, 'turno': numero}, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, e.actores['EVALUADOR' if numero == 0 else 'MEDICO_OCUPACIONAL'])
            session.get(Evaluacion, salida.id_evaluacion)
            if numero == 0: cambios = {'peso_kg': '80.00'}
            else: cambios = {'talla_m': '2.00'} if modulo is imc else {'alcance_salto_cm': '270.0'}
            return modulo.corregir(session, salida.id_evaluacion, correccion_evaluacion(modulo, **cambios), actor=actor)
    uno, dos = ejecutar_ordenado(operar, orden_empresa)
    assert uno.peso_kg == dos.peso_kg == Decimal('80.00')
    assert dos.evaluacion.id_usuario_registro == e.actores['EVALUADOR']
    if modulo is imc:
        assert dos.talla_m == Decimal('2.00') and dos.imc == Decimal('20.00')
    else:
        assert dos.altura_salto_cm == Decimal('50.0') and dos.potencia_pico_w == Decimal('4604.00')
        assert dos.id_autorizacion == e.decision
    with Session(motor_pruebas) as lector:
        assert lector.scalar(select(func.count()).select_from(NotificacionCorreo).where(NotificacionCorreo.id_evaluacion == salida.id_evaluacion)) == 3
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.entidad == 'evaluacion',
            Auditoria.id_entidad == salida.id_evaluacion, Auditoria.accion == 'CORREGIR_EVALUACION')) == 2


@pytest.mark.parametrize('cambio', ['rol', 'activo'])
@pytest.mark.parametrize('primera', ['registro', 'administracion'])
def test_permisos_concurrentes_no_se_toman_del_actor_precargado(db, entorno_evaluaciones, roles_rbac, motor_pruebas, monkeypatch, cambio, primera):
    e = entorno_evaluaciones
    objetivo = e.actores['EVALUADOR']
    nuevo_rol = roles_rbac['ADMINISTRADOR'].id_rol
    db.rollback()
    orden = SimpleNamespace(primero=Event(), segundo=Event(), liberar=Event())
    original_buscar, original_autorizar = usuario_repository.buscar_por_id, usuario_repository.buscar_para_autorizacion
    def sincronizar(session, funcion, identifier, **kwargs):
        if identifier == objetivo and session.info.get('turno') == 1: orden.segundo.set()
        resultado = funcion(session, identifier, **kwargs)
        if identifier == objetivo and session.info.get('turno') == 0:
            orden.primero.set()
            assert orden.liberar.wait(timeout=5)
        return resultado
    def buscar(session, identifier, **kwargs):
        if kwargs.get('bloquear'): return sincronizar(session, original_buscar, identifier, **kwargs)
        return original_buscar(session, identifier, **kwargs)
    def autorizar(session, identifier): return sincronizar(session, original_autorizar, identifier)
    monkeypatch.setattr(usuario_repository, 'buscar_por_id', buscar)
    monkeypatch.setattr(usuario_repository, 'buscar_para_autorizacion', autorizar)
    operaciones = [primera, 'administracion' if primera == 'registro' else 'registro']
    def operar(numero):
        with Session(motor_pruebas, info={'clases_evaluacion': e.clases, 'turno': numero}, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, objetivo)
            assert actor.activo and actor.rol.nombre == 'EVALUADOR'
            if operaciones[numero] == 'administracion':
                admin = session.get(Usuario, e.actores['ADMINISTRADOR'])
                if cambio == 'rol': usuario_service.actualizar(session, objetivo, UsuarioUpdate(id_rol=nuevo_rol), actor=admin)
                else: usuario_service.desactivar(session, objetivo, actor=admin)
                return 'modificado'
            try:
                imc.registrar(session, entrada_evaluacion(e, imc), actor=actor)
                return 'registrado'
            except AppError as error:
                assert error.code == 'ACCESO_DENEGADO' and not session.in_transaction()
                return error.code
    resultados = ejecutar_ordenado(operar, orden)
    assert resultados == (('registrado', 'modificado') if primera == 'registro' else ('modificado', 'ACCESO_DENEGADO'))
    with Session(motor_pruebas) as lector:
        assert lector.scalar(select(func.count()).select_from(Evaluacion).where(Evaluacion.id_trabajador == e.trabajador)) == (1 if primera == 'registro' else 0)
