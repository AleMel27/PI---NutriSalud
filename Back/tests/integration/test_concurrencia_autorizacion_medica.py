from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.empresa import Empresa
from app.models.enums import RolNombre
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import empresa_repository, usuario_repository
from app.schemas.usuario import UsuarioUpdate
from app.services import autorizacion_salto_vertical_service as servicio
from app.services import empresa_service, trabajador_service, usuario_service
from tests.integration.medica_datos import entorno_medico, roles_rbac, entrada_medica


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


def test_dos_decisiones_simultaneas_se_conservan_con_desempate(db, entorno_medico, motor_pruebas):
    e = entorno_medico
    barrera = Barrier(2)
    actores = [e.actores[RolNombre.MEDICO_OCUPACIONAL], e.actores['otro_medico']]
    def decidir(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, actores[numero])
            session.get(Trabajador, e.trabajador)
            assert session.scalar(select(func.count()).select_from(AutorizacionSaltoVertical).where(
                AutorizacionSaltoVertical.id_trabajador == e.trabajador)) == 0
            barrera.wait(timeout=5)
            return servicio.registrar(session, entrada_medica(e, estado='AUTORIZADO' if numero == 0 else 'NO_AUTORIZADO'), actor=actor)
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(decidir, i) for i in range(2)]
        salidas = [f.result(timeout=15) for f in futuros]
    assert len({s.id_autorizacion for s in salidas}) == 2
    with Session(motor_pruebas) as lector:
        filas = lector.scalars(select(AutorizacionSaltoVertical).where(
            AutorizacionSaltoVertical.id_trabajador == e.trabajador).order_by(AutorizacionSaltoVertical.id_autorizacion)).all()
        assert len(filas) == 2 and {f.estado for f in filas} == {'AUTORIZADO', 'NO_AUTORIZADO'}
        assert filas[0].fecha_decision == filas[1].fecha_decision == e.reloj.ahora
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == 'autorizacion_salto_vertical', Auditoria.id_entidad.in_([f.id_autorizacion for f in filas]))) == 2
        esperado = filas[-1].estado
    salida = servicio.consultar_estado(db, e.trabajador, actor=db.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL]))
    assert salida.estado == esperado and salida.ultima_decision.id_autorizacion == max(s.id_autorizacion for s in salidas)


@pytest.mark.parametrize('objetivo', ['trabajador', 'empresa'])
@pytest.mark.parametrize('primera', ['decision', 'desactivar'])
def test_decision_y_desactivacion_respetan_orden_transaccional(db, entorno_medico, motor_pruebas, monkeypatch, objetivo, primera):
    e = entorno_medico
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
    operaciones = [primera, 'desactivar' if primera == 'decision' else 'decision']
    def operar(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True, info={'turno': numero}) as session:
            op = operaciones[numero]
            actor = session.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL if op == 'decision' else RolNombre.ADMINISTRADOR])
            session.get(Trabajador, e.trabajador)
            try:
                if op == 'decision':
                    return servicio.registrar(session, entrada_medica(e), actor=actor).estado
                if objetivo == 'empresa':
                    empresa_service.desactivar(session, e.empresa, actor=actor)
                else:
                    trabajador_service.desactivar(session, e.trabajador, actor=actor)
                return 'desactivado'
            except AppError as error:
                assert op == 'decision' and error.code == ('EMPRESA_INACTIVA' if objetivo == 'empresa' else 'TRABAJADOR_INACTIVO')
                assert not session.in_transaction()
                return error.code
    resultados = ejecutar_ordenado(operar, orden)
    assert resultados[0] == ('AUTORIZADO' if primera == 'decision' else 'desactivado')
    assert resultados[1] == ('desactivado' if primera == 'decision' else ('EMPRESA_INACTIVA' if objetivo == 'empresa' else 'TRABAJADOR_INACTIVO'))
    with Session(motor_pruebas) as lector:
        modelo, identifier = (Empresa, e.empresa) if objetivo == 'empresa' else (Trabajador, e.trabajador)
        assert not lector.get(modelo, identifier).activo
        assert lector.scalar(select(func.count()).select_from(AutorizacionSaltoVertical).where(
            AutorizacionSaltoVertical.id_trabajador == e.trabajador)) == (1 if primera == 'decision' else 0)
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == 'autorizacion_salto_vertical', Auditoria.id_usuario == e.actores[RolNombre.MEDICO_OCUPACIONAL])) == (1 if primera == 'decision' else 0)


@pytest.mark.parametrize('cambio', ['rol', 'activo'])
@pytest.mark.parametrize('primera', ['decision', 'administracion'])
def test_medico_con_cambio_concurrente_relee_estado_sin_invertir_coordinador(db, entorno_medico, roles_rbac, motor_pruebas, monkeypatch, cambio, primera):
    e = entorno_medico
    medico_id = e.actores[RolNombre.MEDICO_OCUPACIONAL]
    rol_destino = roles_rbac[RolNombre.EVALUADOR].id_rol
    db.rollback()
    orden = SimpleNamespace(primero=Event(), segundo=Event(), liberar=Event())
    original_autorizar = usuario_repository.buscar_para_autorizacion
    original_buscar = usuario_repository.buscar_por_id
    def sincronizar(session, funcion, identifier, **kwargs):
        relevante = identifier == medico_id
        if relevante and session.info.get('turno') == 1:
            orden.segundo.set()
        resultado = funcion(session, identifier, **kwargs)
        if relevante and session.info.get('turno') == 0:
            orden.primero.set()
            assert orden.liberar.wait(timeout=5)
        return resultado
    def autorizar(session, identifier):
        return sincronizar(session, original_autorizar, identifier)
    def buscar(session, identifier, **kwargs):
        if kwargs.get('bloquear'):
            return sincronizar(session, original_buscar, identifier, **kwargs)
        return original_buscar(session, identifier, **kwargs)
    monkeypatch.setattr(usuario_repository, 'buscar_para_autorizacion', autorizar)
    monkeypatch.setattr(usuario_repository, 'buscar_por_id', buscar)
    operaciones = [primera, 'administracion' if primera == 'decision' else 'decision']
    def operar(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True, info={'turno': numero}) as session:
            op = operaciones[numero]
            # El médico/rol se precarga incluso cuando la administración tiene el lock.
            medico = session.get(Usuario, medico_id)
            assert medico.activo and medico.rol.nombre == RolNombre.MEDICO_OCUPACIONAL
            if op == 'administracion':
                admin = session.get(Usuario, e.actores[RolNombre.ADMINISTRADOR])
                if cambio == 'rol':
                    usuario_service.actualizar(session, medico_id, UsuarioUpdate(id_rol=rol_destino), actor=admin)
                else:
                    usuario_service.desactivar(session, medico_id, actor=admin)
                return 'modificado'
            try:
                return servicio.registrar(session, entrada_medica(e), actor=medico).estado
            except AppError as error:
                assert error.code == ('PERMISO_MEDICO_REQUERIDO' if cambio == 'rol' else 'ACCESO_DENEGADO')
                assert not session.in_transaction()
                return error.code
    resultados = ejecutar_ordenado(operar, orden)
    if primera == 'decision':
        assert resultados == ('AUTORIZADO', 'modificado')
    else:
        assert resultados == ('modificado', 'PERMISO_MEDICO_REQUERIDO' if cambio == 'rol' else 'ACCESO_DENEGADO')
    with Session(motor_pruebas) as lector:
        medico = lector.get(Usuario, medico_id)
        assert medico.id_rol == rol_destino if cambio == 'rol' else not medico.activo
        assert lector.scalar(select(func.count()).select_from(AutorizacionSaltoVertical).where(
            AutorizacionSaltoVertical.id_trabajador == e.trabajador)) == (1 if primera == 'decision' else 0)
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == 'usuario', Auditoria.id_entidad == medico_id)) == 1


def test_dos_autorizaciones_vigentes_simultaneas_solo_una(db, entorno_medico, motor_pruebas):
    e = entorno_medico
    barrera = Barrier(2)
    ids = [e.actores[RolNombre.MEDICO_OCUPACIONAL], e.actores['otro_medico']]
    def decidir(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, ids[numero])
            barrera.wait(timeout=5)
            try:
                servicio.registrar(session, entrada_medica(e), actor=actor)
                return 'AUTORIZADO'
            except AppError as error:
                assert not session.in_transaction()
                return error.code
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(decidir, i) for i in range(2)]
        resultados = [f.result(timeout=15) for f in futuros]
    assert sorted(resultados) == ['AUTORIZACION_VIGENTE', 'AUTORIZADO']
    with Session(motor_pruebas) as lector:
        assert lector.scalar(select(func.count()).select_from(AutorizacionSaltoVertical).where(
            AutorizacionSaltoVertical.id_trabajador == e.trabajador)) == 1
