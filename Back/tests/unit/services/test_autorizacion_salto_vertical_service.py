from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import OperationalError

from app.core.exceptions import AppError
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.empresa import Empresa
from app.models.enums import EstadoAutorizacionSaltoVertical as Decision, RolNombre
from app.models.rol import Rol
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.schemas import autorizacion_salto_vertical as schemas
from app.schemas.paginacion import PaginacionParams
from app.services import autorizacion_salto_vertical_service as servicio

AHORA = datetime(2026, 12, 3, 12)
OBSERVACION = 'Observación médica sintética y confidencial'


@pytest.fixture
def entorno(db, monkeypatch):
    reloj = Mock(return_value=AHORA.replace(tzinfo=timezone(timedelta(hours=-5))))
    monkeypatch.setattr(servicio, 'ahora_peru', reloj)
    monkeypatch.setattr(schemas, 'ahora_peru', reloj)
    actor = Usuario(id_usuario=9, activo=True, id_rol=2, rol=Rol(id_rol=2, nombre=RolNombre.MEDICO_OCUPACIONAL))
    trabajador = Trabajador(id_trabajador=7, id_empresa=3, activo=True, correo_verificado=False)
    empresa = Empresa(id_empresa=3, activo=True)
    decision = AutorizacionSaltoVertical(id_autorizacion=11, id_trabajador=7, id_medico=9,
        estado=Decision.AUTORIZADO, observacion=OBSERVACION, fecha_decision=AHORA - timedelta(minutes=5), fecha_vencimiento=None)
    funciones = dict(autorizar=Mock(return_value=actor), trabajador=Mock(return_value=trabajador),
        empresa=Mock(return_value=empresa), ultima=Mock(return_value=decision), listar=Mock(return_value=[decision]), auditar=Mock())
    def registrar(session, entidad):
        entidad.id_autorizacion = 12
        return entidad
    funciones['registrar'] = Mock(side_effect=registrar)
    monkeypatch.setattr(servicio, 'autorizar_actor', funciones['autorizar'])
    monkeypatch.setattr(servicio.trabajador_repository, 'buscar_por_id', funciones['trabajador'])
    monkeypatch.setattr(servicio.empresa_repository, 'buscar_por_id', funciones['empresa'])
    for nombre, clave in [('registrar', 'registrar'), ('obtener_ultima', 'ultima'), ('listar_historial', 'listar')]:
        monkeypatch.setattr(servicio.repository, nombre, funciones[clave])
    monkeypatch.setattr(servicio.auditoria_service, 'registrar', funciones['auditar'])
    return SimpleNamespace(actor=actor, persona=trabajador, compania=empresa, decision=decision, reloj=reloj, **funciones)


def entrada(**cambios):
    return schemas.AutorizacionSaltoVerticalCreate(id_trabajador=7, estado=Decision.AUTORIZADO,
        observacion=OBSERVACION, fecha_vencimiento=AHORA + timedelta(days=1)).model_copy(update=cambios)


@pytest.mark.parametrize('estado,vencimiento', [(Decision.AUTORIZADO, AHORA + timedelta(minutes=1)), (Decision.NO_AUTORIZADO, None)])
def test_registrar_decision_medico_fecha_servidor_y_auditoria_minima(db, entorno, estado, vencimiento):
    entorno.ultima.return_value = None
    orden = []
    def registrar(session, decision):
        decision.id_autorizacion = 12
        orden.append('registrar')
        return decision
    entorno.registrar.side_effect = registrar
    entorno.auditar.side_effect = lambda *args: orden.append('auditar')
    db.commit.side_effect = lambda: orden.append('commit')
    salida = servicio.registrar(db, entrada(estado=estado, fecha_vencimiento=vencimiento), actor=entorno.actor)
    assert (salida.id_medico, salida.fecha_decision, salida.fecha_vencimiento) == (9, AHORA, vencimiento)
    assert salida.observacion == OBSERVACION and salida.estado == estado
    assert not entorno.persona.correo_verificado  # No exige correo OTP.
    evento = entorno.auditar.call_args.args[1]
    assert evento.detalle == {'estado': estado.value}
    assert (evento.id_usuario, evento.entidad, evento.id_entidad) == (9, 'autorizacion_salto_vertical', 12)
    assert OBSERVACION not in evento.model_dump_json()
    assert orden == ['registrar', 'auditar', 'commit']
    if estado == Decision.AUTORIZADO:
        entorno.ultima.assert_called_once_with(db, 7, hasta=AHORA, bloquear=True, incluir_observacion=False)
    else:
        entorno.ultima.assert_not_called()
    db.rollback.assert_not_called()
    assert entorno.decision.id_autorizacion == 11  # La anterior no se modifica.


@pytest.mark.parametrize('rol', [RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR])
@pytest.mark.parametrize('operacion', ['registrar', 'historial'])
def test_operaciones_medicas_rechazan_otros_roles(db, entorno, rol, operacion):
    entorno.actor.rol.nombre = rol
    with pytest.raises(AppError) as error:
        if operacion == 'registrar':
            servicio.registrar(db, entrada(), actor=entorno.actor)
        else:
            servicio.historial(db, 7, PaginacionParams(), actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (403, 'PERMISO_MEDICO_REQUERIDO')
    entorno.trabajador.assert_not_called()
    entorno.registrar.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize('operacion', ['registrar', 'consultar_estado', 'historial', 'exigir_vigente'])
def test_actor_invalido_o_desactivado_no_es_aceptado(db, entorno, operacion):
    entorno.autorizar.side_effect = AppError(403, 'No tiene permisos para realizar esta operación', 'ACCESO_DENEGADO')
    with pytest.raises(AppError) as error:
        if operacion == 'registrar':
            servicio.registrar(db, entrada(), actor=entorno.actor)
        elif operacion == 'historial':
            servicio.historial(db, 7, PaginacionParams(), actor=entorno.actor)
        elif operacion == 'exigir_vigente':
            servicio.exigir_vigente(db, 7, AHORA, actor=entorno.actor)
        else:
            servicio.consultar_estado(db, 7, actor=entorno.actor)
    assert error.value.code == 'ACCESO_DENEGADO'
    entorno.trabajador.assert_not_called()
    db.commit.assert_not_called()
    if operacion == 'exigir_vigente':
        db.rollback.assert_not_called()
    else:
        db.rollback.assert_called_once()


@pytest.mark.parametrize('problema,codigo', [('ausente', 'TRABAJADOR_NO_ENCONTRADO'),
    ('desaparece', 'TRABAJADOR_NO_ENCONTRADO'), ('empresa', 'EMPRESA_NO_ENCONTRADA'),
    ('asociacion', 'ACCESO_DENEGADO'), ('inactivo', 'TRABAJADOR_INACTIVO'), ('empresa_inactiva', 'EMPRESA_INACTIVA')])
def test_rechazos_de_empresa_y_trabajador(db, entorno, problema, codigo):
    if problema == 'ausente':
        entorno.trabajador.return_value = None
    elif problema == 'desaparece':
        entorno.trabajador.side_effect = [entorno.persona, None]
    elif problema == 'empresa':
        entorno.empresa.return_value = None
    elif problema == 'asociacion':
        entorno.compania.id_empresa = 4
    elif problema == 'inactivo':
        entorno.persona.activo = False
    else:
        entorno.compania.activo = False
    with pytest.raises(AppError) as error:
        servicio.registrar(db, entrada(), actor=entorno.actor)
    assert error.value.code == codigo
    entorno.registrar.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize('estado,vencimiento', [(Decision.AUTORIZADO, AHORA),
    (Decision.AUTORIZADO, AHORA - timedelta(seconds=1)),
    (Decision.NO_AUTORIZADO, AHORA + timedelta(minutes=1))])
def test_revalida_vencimiento_con_fecha_decision_real(db, entorno, estado, vencimiento):
    with pytest.raises(AppError) as error:
        servicio.registrar(db, entrada(estado=estado, fecha_vencimiento=vencimiento), actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (422, 'ERROR_VALIDACION')
    assert OBSERVACION not in str(error.value)
    entorno.registrar.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize('paso', ['registrar', 'auditar', 'commit'])
def test_fallos_de_escritura_revierte_y_no_devuelve_exito(db, entorno, paso):
    entorno.ultima.return_value = None
    fallo = OperationalError('ficticio', {}, Exception('error interno ficticio'))
    (db.commit if paso == 'commit' else getattr(entorno, paso)).side_effect = fallo
    with pytest.raises(OperationalError) as error:
        servicio.registrar(db, entrada(), actor=entorno.actor)
    assert error.value is fallo
    db.rollback.assert_called_once()


@pytest.mark.parametrize('estado,vencimiento,esperado', [
    (None, None, 'PENDIENTE'), (Decision.AUTORIZADO, None, 'AUTORIZADO'),
    (Decision.AUTORIZADO, AHORA + timedelta(seconds=1), 'AUTORIZADO'),
    (Decision.AUTORIZADO, AHORA, 'VENCIDO'),
    (Decision.AUTORIZADO, AHORA - timedelta(seconds=1), 'VENCIDO'),
    (Decision.NO_AUTORIZADO, None, 'NO_AUTORIZADO')])
@pytest.mark.parametrize('rol', list(RolNombre))
def test_estado_y_privacidad_por_rol(db, entorno, estado, vencimiento, esperado, rol):
    entorno.actor.rol.nombre = rol
    entorno.decision.estado, entorno.decision.fecha_vencimiento = estado, vencimiento
    if estado is None:
        entorno.ultima.return_value = None
    salida = servicio.consultar_estado(db, 7, actor=entorno.actor)
    assert salida.estado == esperado
    entorno.ultima.assert_called_once_with(db, 7, hasta=AHORA, bloquear=True,
                                          incluir_observacion=rol == RolNombre.MEDICO_OCUPACIONAL)
    if rol == RolNombre.MEDICO_OCUPACIONAL:
        assert isinstance(salida, schemas.AutorizacionSaltoVerticalEstadoResponse)
        assert (salida.ultima_decision is None) == (estado is None)
    else:
        assert isinstance(salida, schemas.AutorizacionSaltoVerticalEstadoResumen)
        assert set(salida.model_dump()) == {'id_trabajador', 'estado'}
        assert OBSERVACION not in salida.model_dump_json()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_estado_historico_un_instante_y_consulta_sin_requerir_activos(db, entorno):
    entorno.persona.activo = entorno.compania.activo = False
    antes = AHORA - timedelta(minutes=1)
    salida = servicio.consultar_estado(db, 7, actor=entorno.actor, hasta=antes)
    assert salida.estado == 'AUTORIZADO'
    assert entorno.ultima.call_args.kwargs['hasta'] == antes
    entorno.reloj.assert_not_called()


@pytest.mark.parametrize('operacion', ['consultar_estado', 'exigir_vigente'])
@pytest.mark.parametrize('fecha', [AHORA.replace(tzinfo=timezone.utc), AHORA.replace(microsecond=1), datetime(999, 1, 1)])
def test_fecha_de_referencia_respeta_contrato(db, entorno, operacion, fecha):
    with pytest.raises(AppError) as error:
        if operacion == 'consultar_estado':
            servicio.consultar_estado(db, 7, actor=entorno.actor, hasta=fecha)
        else:
            servicio.exigir_vigente(db, 7, fecha, actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (422, 'ERROR_VALIDACION')
    entorno.ultima.assert_not_called()


@pytest.mark.parametrize('vacio', [False, True])
def test_historial_pagina_en_sql_y_sin_conteo_innecesario(db, entorno, vacio):
    if vacio:
        entorno.listar.return_value = []
    salida = servicio.historial(db, 7, PaginacionParams(page=3, size=2), actor=entorno.actor)
    entorno.listar.assert_called_once_with(db, 7, offset=4, limit=2, bloquear=True)
    assert len(salida.autorizaciones) == (0 if vacio else 1)
    assert salida.id_trabajador == 7
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize('consulta', ['estado', 'historial'])
def test_fallo_consulta_libera_bloqueos(db, entorno, consulta):
    (entorno.ultima if consulta == 'estado' else entorno.listar).side_effect = RuntimeError('ficticio')
    with pytest.raises(RuntimeError):
        if consulta == 'estado':
            servicio.consultar_estado(db, 7, actor=entorno.actor)
        else:
            servicio.historial(db, 7, PaginacionParams(), actor=entorno.actor)
    db.rollback.assert_called_once()


@pytest.mark.parametrize('referencia', [AHORA, AHORA - timedelta(minutes=1), AHORA + timedelta(minutes=1)])
def test_exigir_vigente_devuelve_orm_sin_confirmar_ni_revertir(db, entorno, referencia):
    assert servicio.exigir_vigente(db, 7, referencia, actor=entorno.actor) is entorno.decision
    assert entorno.ultima.call_count == (1 if referencia == AHORA else 2)
    entorno.reloj.assert_called_once()
    db.commit.assert_not_called()
    db.rollback.assert_not_called()
    db.close.assert_not_called()
    entorno.auditar.assert_not_called()


@pytest.mark.parametrize('estado,vencimiento,codigo', [(None, None, 'AUTORIZACION_PENDIENTE'),
    (Decision.NO_AUTORIZADO, None, 'SALTO_NO_AUTORIZADO'),
    (Decision.AUTORIZADO, AHORA, 'AUTORIZACION_VENCIDA')])
def test_exigir_estado_actual_impide_eludir_restriccion_con_fecha_antigua(db, entorno, estado, vencimiento, codigo):
    entorno.decision.estado, entorno.decision.fecha_vencimiento = estado, vencimiento
    if estado is None:
        entorno.ultima.return_value = None
    with pytest.raises(AppError) as error:
        servicio.exigir_vigente(db, 7, AHORA - timedelta(days=1), actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (409, codigo)
    entorno.ultima.assert_called_once()
    db.rollback.assert_not_called()


@pytest.mark.parametrize('problema,codigo', [('trabajador', 'AUTORIZACION_NO_VIGENTE'),
    ('ausente', 'AUTORIZACION_PENDIENTE'), ('restriccion', 'SALTO_NO_AUTORIZADO'), ('vencimiento', 'AUTORIZACION_VENCIDA')])
def test_exigir_autorizacion_aplicable_y_actual_validas_del_trabajador(db, entorno, problema, codigo):
    previa = AutorizacionSaltoVertical(id_autorizacion=10, id_trabajador=7, estado=Decision.AUTORIZADO,
        fecha_vencimiento=None)
    if problema == 'trabajador':
        previa.id_autorizacion, previa.id_trabajador = 11, 8
    elif problema == 'ausente':
        previa = None
    elif problema == 'restriccion':
        previa.estado = Decision.NO_AUTORIZADO
    elif problema == 'vencimiento':
        previa.fecha_vencimiento = AHORA - timedelta(minutes=2)
    entorno.ultima.side_effect = [entorno.decision, previa]
    with pytest.raises(AppError) as error:
        servicio.exigir_vigente(db, 7, AHORA - timedelta(minutes=1), actor=entorno.actor)
    assert error.value.code == codigo
    db.commit.assert_not_called()


def test_renovacion_favorable_no_inventa_rechazo_del_historial_valido(db, entorno):
    previa = AutorizacionSaltoVertical(id_autorizacion=10, id_trabajador=7, estado=Decision.AUTORIZADO, fecha_vencimiento=None)
    entorno.ultima.side_effect = [entorno.decision, previa]
    assert servicio.exigir_vigente(db, 7, AHORA - timedelta(minutes=1), actor=entorno.actor) is previa
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_helper_rechaza_decision_actual_de_otro_trabajador(db, entorno):
    entorno.decision.id_trabajador = 8
    with pytest.raises(AppError) as error:
        servicio.exigir_vigente(db, 7, AHORA, actor=entorno.actor)
    assert error.value.code == 'AUTORIZACION_NO_VIGENTE'
    db.commit.assert_not_called()


@pytest.mark.parametrize('vencimiento', [None, AHORA + timedelta(seconds=1)])
def test_impide_autorizar_durante_vigencia(db, entorno, vencimiento):
    entorno.decision.fecha_vencimiento = vencimiento
    with pytest.raises(AppError) as error:
        servicio.registrar(db, entrada(), actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (409, 'AUTORIZACION_VIGENTE')
    entorno.registrar.assert_not_called()
    entorno.auditar.assert_not_called()
    db.rollback.assert_called_once()


def test_renueva_al_vencer_exactamente(db, entorno):
    entorno.decision.fecha_vencimiento = AHORA
    salida = servicio.registrar(db, entrada(), actor=entorno.actor)
    assert salida.estado == Decision.AUTORIZADO and salida.id_autorizacion == 12
    assert entorno.decision.fecha_vencimiento == AHORA


def test_revocacion_anticipada(db, entorno):
    salida = servicio.registrar(db, entrada(estado=Decision.NO_AUTORIZADO, fecha_vencimiento=None), actor=entorno.actor)
    assert salida.estado == Decision.NO_AUTORIZADO
    assert entorno.decision.estado == Decision.AUTORIZADO


def test_servicio_rechaza_autorizacion_sin_vencimiento(db, entorno):
    with pytest.raises(AppError) as error:
        servicio.registrar(db, entrada(fecha_vencimiento=None), actor=entorno.actor)
    assert error.value.status_code == 422
    entorno.registrar.assert_not_called()
