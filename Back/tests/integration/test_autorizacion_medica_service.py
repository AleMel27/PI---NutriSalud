from datetime import timedelta

import pytest
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.empresa import Empresa
from app.models.enums import RolNombre
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import auditoria_repository
from app.schemas.paginacion import PaginacionParams
from app.services import autorizacion_salto_vertical_service as servicio
from tests.integration.medica_datos import entorno_medico, roles_rbac, entrada_medica, sembrar_decision


def test_registro_real_conserva_historial_medico_servidor_y_auditoria(db, entorno_medico, motor_pruebas):
    e = entorno_medico
    actor = db.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL])
    primera = servicio.registrar(db, entrada_medica(e), actor=actor)
    e.reloj.ahora += timedelta(seconds=1)
    segunda = servicio.registrar(db, entrada_medica(e, estado='NO_AUTORIZADO'), actor=actor)
    assert primera.id_autorizacion != segunda.id_autorizacion
    assert primera.id_medico == segunda.id_medico == e.actores[RolNombre.MEDICO_OCUPACIONAL]
    assert primera.fecha_decision + timedelta(seconds=1) == segunda.fecha_decision == e.reloj.ahora
    with Session(motor_pruebas) as lector:
        antigua = lector.get(AutorizacionSaltoVertical, primera.id_autorizacion)
        assert antigua.estado == 'AUTORIZADO' and antigua.fecha_vencimiento == primera.fecha_vencimiento
        assert not lector.get(Trabajador, e.trabajador).correo_verificado
        eventos = lector.scalars(select(Auditoria).where(Auditoria.entidad == 'autorizacion_salto_vertical',
            Auditoria.id_entidad.in_([primera.id_autorizacion, segunda.id_autorizacion]))).all()
        assert len(eventos) == 2 and {a.detalle['estado'] for a in eventos} == {'AUTORIZADO', 'NO_AUTORIZADO'}
        assert all(a.id_usuario == primera.id_medico and 'observacion' not in str(a.detalle).lower() for a in eventos)


@pytest.mark.parametrize('rol', [RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR])
@pytest.mark.parametrize('operacion', ['registrar', 'historial'])
def test_permiso_medico_real_rechaza_otros_roles(db, entorno_medico, rol, operacion):
    e = entorno_medico
    actor = db.get(Usuario, e.actores[rol])
    with pytest.raises(AppError) as error:
        if operacion == 'registrar':
            servicio.registrar(db, entrada_medica(e), actor=actor)
        else:
            servicio.historial(db, e.trabajador, PaginacionParams(), actor=actor)
    assert (error.value.status_code, error.value.code) == (403, 'PERMISO_MEDICO_REQUERIDO')
    assert not db.in_transaction()
    assert db.scalar(select(func.count()).select_from(AutorizacionSaltoVertical).where(
        AutorizacionSaltoVertical.id_trabajador == e.trabajador)) == 0


@pytest.mark.parametrize('problema,codigo', [('medico', 'ACCESO_DENEGADO'),
    ('trabajador', 'TRABAJADOR_INACTIVO'), ('empresa', 'EMPRESA_INACTIVA')])
def test_actividad_real_antes_de_escritura(db, entorno_medico, problema, codigo):
    e = entorno_medico
    actor_id = e.actores[RolNombre.MEDICO_OCUPACIONAL]
    actor = db.get(Usuario, actor_id)
    modelo, identifier = {'medico': (Usuario, actor_id), 'trabajador': (Trabajador, e.trabajador),
                          'empresa': (Empresa, e.empresa)}[problema]
    db.get(modelo, identifier).activo = False
    db.commit()
    with pytest.raises(AppError) as error:
        servicio.registrar(db, entrada_medica(e), actor=actor)
    assert error.value.code == codigo
    assert db.scalar(select(func.count()).select_from(AutorizacionSaltoVertical).where(
        AutorizacionSaltoVertical.id_trabajador == e.trabajador)) == 0


@pytest.mark.parametrize('estado,vencimiento,esperado', [
    (None, None, 'PENDIENTE'), ('AUTORIZADO', None, 'AUTORIZADO'),
    ('AUTORIZADO', 1, 'AUTORIZADO'), ('AUTORIZADO', 0, 'VENCIDO'),
    ('AUTORIZADO', -1, 'VENCIDO'), ('NO_AUTORIZADO', None, 'NO_AUTORIZADO')])
@pytest.mark.parametrize('rol', list(RolNombre))
def test_estado_real_y_privacidad_con_decision_y_futuro_excluido(db, entorno_medico, estado, vencimiento, esperado, rol):
    e = entorno_medico
    if estado is not None:
        sembrar_decision(db, e, fecha=e.reloj.ahora - timedelta(minutes=2), estado=estado,
            vencimiento=e.reloj.ahora + timedelta(seconds=vencimiento) if vencimiento is not None else None)
    sembrar_decision(db, e, fecha=e.reloj.ahora + timedelta(minutes=1), estado='NO_AUTORIZADO')
    db.commit()
    salida = servicio.consultar_estado(db, e.trabajador, actor=db.get(Usuario, e.actores[rol]))
    assert salida.estado == esperado and not db.in_transaction()
    if rol == RolNombre.MEDICO_OCUPACIONAL:
        assert (salida.ultima_decision is None) == (estado is None)
    else:
        assert set(salida.model_dump()) == {'id_trabajador', 'estado'}
        assert 'confidencial' not in salida.model_dump_json()


def test_desempate_restriccion_vencimiento_no_rescata_antiguas_y_consulta_historica(db, entorno_medico):
    e = entorno_medico
    antigua = sembrar_decision(db, e, fecha=e.reloj.ahora - timedelta(minutes=2))
    antigua_id = antigua.id_autorizacion
    vencida = sembrar_decision(db, e, fecha=e.reloj.ahora - timedelta(minutes=1), vencimiento=e.reloj.ahora)
    vencida_id = vencida.id_autorizacion
    db.commit()
    actor = db.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL])
    actual = servicio.consultar_estado(db, e.trabajador, actor=actor)
    assert actual.estado == 'VENCIDO' and actual.ultima_decision.id_autorizacion == vencida_id
    historica = servicio.consultar_estado(db, e.trabajador, actor=actor, hasta=e.reloj.ahora - timedelta(minutes=2))
    assert historica.estado == 'AUTORIZADO' and historica.ultima_decision.id_autorizacion == antigua_id
    restricciones = [sembrar_decision(db, e, estado=estado) for estado in ['AUTORIZADO', 'NO_AUTORIZADO']]
    ultimo_id = restricciones[-1].id_autorizacion
    db.commit()
    actual = servicio.consultar_estado(db, e.trabajador, actor=actor)
    assert actual.estado == 'NO_AUTORIZADO' and actual.ultima_decision.id_autorizacion == ultimo_id


@pytest.mark.parametrize('cantidad', [0, 1, 10])
def test_historial_paginado_y_consultas_acotadas_sin_n_mas_uno(db, entorno_medico, motor_pruebas, consultas, cantidad):
    e = entorno_medico
    ids = [sembrar_decision(db, e).id_autorizacion for _ in range(cantidad)]
    db.commit()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        actor = nueva.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL])
        consultas.clear()
        salida = servicio.historial(nueva, e.trabajador, PaginacionParams(page=2, size=3), actor=actor)
        assert [a.id_autorizacion for a in salida.autorizaciones] == sorted(ids, reverse=True)[3:6]
        assert len(consultas) == 5
        salida.model_dump_json()
        assert len(consultas) == 5 and not nueva.in_transaction()
        assert 'LIMIT' in consultas[-1] and 'FOR UPDATE' in consultas[-1]


@pytest.mark.parametrize('rol', list(RolNombre))
def test_estado_unica_decision_y_proyeccion_sin_observacion_no_medica(db, entorno_medico, motor_pruebas, consultas, rol):
    e = entorno_medico
    sembrar_decision(db, e)
    db.commit()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        actor = nueva.get(Usuario, e.actores[rol])
        consultas.clear()
        salida = servicio.consultar_estado(nueva, e.trabajador, actor=actor)
        assert len(consultas) == 5
        assert ('autorizacion_salto_vertical.observacion' in consultas[-1]) == (rol == RolNombre.MEDICO_OCUPACIONAL)
    salida.model_dump_json()
    assert len(consultas) == 5


@pytest.mark.parametrize('referencia', ['ahora', 'antes'])
def test_helper_orm_vinculado_sin_commit_y_consultas(db, entorno_medico, motor_pruebas, consultas, referencia):
    e = entorno_medico
    registro = sembrar_decision(db, e, fecha=e.reloj.ahora - timedelta(minutes=5))
    identifier = registro.id_autorizacion
    db.commit()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        actor = nueva.get(Usuario, e.actores[RolNombre.EVALUADOR])
        consultas.clear()
        instante = e.reloj.ahora if referencia == 'ahora' else e.reloj.ahora - timedelta(minutes=1)
        actual = servicio.exigir_vigente(nueva, e.trabajador, instante, actor=actor)
        assert inspect(actual).session is nueva and actual.id_autorizacion == identifier
        assert nueva.in_transaction() and len(consultas) == (5 if referencia == 'ahora' else 6)
        assert 'observacion' in inspect(actual).unloaded
        nueva.rollback()


@pytest.mark.parametrize('posterior,codigo', [('NO_AUTORIZADO', 'SALTO_NO_AUTORIZADO'),
    ('VENCIDO', 'AUTORIZACION_VENCIDA')])
def test_fecha_antigua_no_elude_decision_actual(db, entorno_medico, posterior, codigo):
    e = entorno_medico
    antes = e.reloj.ahora - timedelta(minutes=2)
    sembrar_decision(db, e, fecha=antes)
    sembrar_decision(db, e, fecha=e.reloj.ahora - timedelta(minutes=1),
        estado='NO_AUTORIZADO' if posterior == 'NO_AUTORIZADO' else 'AUTORIZADO',
        vencimiento=e.reloj.ahora if posterior == 'VENCIDO' else None)
    db.commit()
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    with pytest.raises(AppError) as error:
        servicio.exigir_vigente(db, e.trabajador, antes, actor=actor)
    assert error.value.code == codigo and db.in_transaction()
    db.rollback()


def test_renovacion_favorable_conserva_autorizacion_historica_valida(db, entorno_medico):
    e = entorno_medico
    antes = e.reloj.ahora - timedelta(minutes=2)
    antigua = sembrar_decision(db, e, fecha=antes)
    identifier = antigua.id_autorizacion
    sembrar_decision(db, e, fecha=e.reloj.ahora - timedelta(minutes=1))
    db.commit()
    aplicable = servicio.exigir_vigente(db, e.trabajador, antes, actor=db.get(Usuario, e.actores[RolNombre.EVALUADOR]))
    assert aplicable.id_autorizacion == identifier
    db.rollback()


def test_registrar_decision_selects_sin_refresh_posterior(db, entorno_medico, motor_pruebas, consultas):
    e = entorno_medico
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        actor = nueva.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL])
        consultas.clear()
        salida = servicio.registrar(nueva, entrada_medica(e), actor=actor)
        assert len(consultas) == 5 and not nueva.in_transaction()
    salida.model_dump_json()
    assert len(consultas) == 5


def test_auditoria_fallida_revierte_solo_decision_nueva(db, entorno_medico, motor_pruebas, monkeypatch):
    e = entorno_medico
    anterior = sembrar_decision(db, e)
    anterior_id = anterior.id_autorizacion
    db.commit()
    original = auditoria_repository.registrar
    def fallar(session, evento):
        evento.accion = None
        return original(session, evento)
    monkeypatch.setattr(auditoria_repository, 'registrar', fallar)
    actor = db.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL])
    with pytest.raises(IntegrityError) as error:
        servicio.registrar(db, entrada_medica(e, estado='NO_AUTORIZADO'), actor=actor)
    assert error.value.orig.args[0] == 1048 and not db.in_transaction()
    with Session(motor_pruebas) as lector:
        assert lector.scalars(select(AutorizacionSaltoVertical.id_autorizacion).where(
            AutorizacionSaltoVertical.id_trabajador == e.trabajador)).all() == [anterior_id]
        assert lector.get(AutorizacionSaltoVertical, anterior_id).estado == 'AUTORIZADO'
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == 'autorizacion_salto_vertical', Auditoria.id_usuario == e.actores[RolNombre.MEDICO_OCUPACIONAL])) == 0


def test_snapshot_previo_no_oculta_restriccion_tras_bloquear(db, entorno_medico, motor_pruebas):
    e = entorno_medico
    anterior = sembrar_decision(db, e)
    identifier = anterior.id_autorizacion
    db.commit()
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    assert db.get(AutorizacionSaltoVertical, identifier).estado == 'AUTORIZADO'
    with Session(motor_pruebas) as otra:
        sembrar_decision(otra, e, estado='NO_AUTORIZADO')
        otra.commit()
    with pytest.raises(AppError) as error:
        servicio.exigir_vigente(db, e.trabajador, e.reloj.ahora, actor=actor)
    assert error.value.code == 'SALTO_NO_AUTORIZADO'
    db.rollback()


def test_vencimiento_validado_antes_de_esperar_se_revalida_con_fecha_servidor(db, entorno_medico):
    e = entorno_medico
    solicitud = entrada_medica(e, vencimiento=e.reloj.ahora + timedelta(seconds=1))
    e.reloj.ahora += timedelta(seconds=1)
    with pytest.raises(AppError) as error:
        servicio.registrar(db, solicitud, actor=db.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL]))
    assert (error.value.status_code, error.value.code) == (422, 'ERROR_VALIDACION')
    assert db.scalar(select(func.count()).select_from(AutorizacionSaltoVertical).where(
        AutorizacionSaltoVertical.id_trabajador == e.trabajador)) == 0


def test_helper_administrador_no_tiene_permiso_clinico(db, entorno_medico):
    e = entorno_medico
    with pytest.raises(AppError) as error:
        servicio.exigir_vigente(db, e.trabajador, e.reloj.ahora, actor=db.get(Usuario, e.actores[RolNombre.ADMINISTRADOR]))
    assert (error.value.status_code, error.value.code) == (403, 'ACCESO_DENEGADO')
    db.rollback()


def test_helper_no_acepta_fecha_evaluada_en_vencimiento_aunque_hoy_este_vigente(db, entorno_medico):
    e = entorno_medico
    vencimiento = e.reloj.ahora + timedelta(seconds=1)
    sembrar_decision(db, e, vencimiento=vencimiento)
    db.commit()
    with pytest.raises(AppError) as error:
        servicio.exigir_vigente(db, e.trabajador, vencimiento, actor=db.get(Usuario, e.actores[RolNombre.EVALUADOR]))
    assert error.value.code == 'AUTORIZACION_VENCIDA'
    db.rollback()
