from datetime import date, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import MultipleResultsFound, OperationalError

from app.core.exceptions import AppError
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.clasificacion_imc import ClasificacionIMC
from app.models.empresa import Empresa
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.rol import Rol
from app.models.tipo_evaluacion import TipoEvaluacion
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.schemas.evaluacion_imc import EvaluacionIMCCreate, EvaluacionIMCUpdate
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalCreate, EvaluacionSaltoVerticalUpdate
from app.schemas.filtros import EvaluacionFiltros
from app.schemas.paginacion import PaginacionParams
from app.services import evaluacion_service as comun, evaluacion_imc_service as imc, evaluacion_salto_vertical_service as salto
from app.services import autorizacion_salto_vertical_service as medico
from app.utils import autorizacion
from tests.unit.datos import FECHA, EMPRESA_RESPUESTA, TRABAJADOR_RESPUESTA, EVALUACION_RESPUESTA, CLASIFICACION_RESPUESTA


@pytest.fixture
def entorno(db, monkeypatch):
    actor = Usuario(id_usuario=9, activo=True, id_rol=2, rol=Rol(id_rol=2, nombre='EVALUADOR'))
    worker = Trabajador(**dict(TRABAJADOR_RESPUESTA, id_trabajador=1, fecha_nacimiento=date(1990, 1, 1),
        correo_verificado=True, fecha_verificacion_correo=FECHA))
    empresa = Empresa(**EMPRESA_RESPUESTA)
    cab = Evaluacion(**dict(EVALUACION_RESPUESTA, id_usuario_registro=9, observaciones='Nota clínica privada'))
    clase = ClasificacionIMC(**CLASIFICACION_RESPUESTA)
    dimc = EvaluacionIMC(id_evaluacion=1, evaluacion=cab, peso_kg=Decimal('75.00'), talla_m=Decimal('1.75'),
        imc=Decimal('24.49'), id_clasificacion=1, clasificacion=clase)
    dsalto = EvaluacionSaltoVertical(id_evaluacion=1, evaluacion=cab, peso_kg=Decimal('75.00'),
        alcance_pie_cm=Decimal('220.0'), alcance_salto_cm=Decimal('260.0'),
        altura_salto_cm=Decimal('40.0'), potencia_pico_w=Decimal('3770.50'), id_autorizacion=8)
    autorizada = AutorizacionSaltoVertical(id_autorizacion=8, id_trabajador=1, estado='AUTORIZADO',
        fecha_decision=FECHA - timedelta(days=1), fecha_vencimiento=None)
    monkeypatch.setattr(comun, 'ahora_peru', lambda: (FECHA + timedelta(hours=1)).replace(tzinfo=timezone(timedelta(hours=-5))))
    monkeypatch.setattr(medico, 'ahora_peru', lambda: FECHA.replace(tzinfo=timezone(timedelta(hours=-5))))
    monkeypatch.setattr(autorizacion, 'inspect', lambda *args, **kw: SimpleNamespace(session=db, persistent=True, identity=(9,)))
    monkeypatch.setattr(imc.notificacion_correo_service, 'preparar_correccion', Mock(return_value=(comun.TipoNotificacion.CORRECCION, 0)))
    funciones = dict(actor_buscar=Mock(return_value=actor), worker_buscar=Mock(return_value=worker),
        empresa_buscar=Mock(return_value=empresa), cab_buscar=Mock(return_value=cab), clase=Mock(return_value=clase),
        dimc=Mock(return_value=dimc), dsalto=Mock(return_value=dsalto), autorizacion=Mock(return_value=autorizada),
        auditar=Mock(), notificar=Mock())
    monkeypatch.setattr(autorizacion.usuario_repository, 'buscar_para_autorizacion', funciones['actor_buscar'])
    monkeypatch.setattr(comun.trabajador_repository, 'buscar_por_id', funciones['worker_buscar'])
    monkeypatch.setattr(comun.empresa_repository, 'buscar_por_id', funciones['empresa_buscar'])
    monkeypatch.setattr(comun.repository, 'buscar_por_id', funciones['cab_buscar'])
    monkeypatch.setattr(imc.clasificacion_imc_repository, 'buscar_por_imc', funciones['clase'])
    monkeypatch.setattr(imc.repository, 'buscar_por_evaluacion', funciones['dimc'])
    monkeypatch.setattr(salto.repository, 'buscar_por_evaluacion', funciones['dsalto'])
    monkeypatch.setattr(salto.autorizacion_salto_vertical_repository, 'obtener_ultima', funciones['autorizacion'])
    monkeypatch.setattr(comun.auditoria_service, 'registrar', funciones['auditar'])
    monkeypatch.setattr(comun.notificacion_correo_repository, 'registrar', funciones['notificar'])
    tipo = Mock(side_effect=lambda session, codigo: TipoEvaluacion(id_tipo_evaluacion=1 if codigo == 'IMC' else 2, codigo=codigo))
    monkeypatch.setattr(comun.tipo_evaluacion_repository, 'buscar_por_codigo', tipo)
    contador = [10]
    def cab_registrar(session, entidad):
        contador[0] += 1
        entidad.id_evaluacion, entidad.fecha_registro = contador[0], FECHA
        return entidad
    registrar = Mock(side_effect=cab_registrar)
    monkeypatch.setattr(comun.repository, 'registrar', registrar)
    guardar_imc, guardar_salto = Mock(side_effect=lambda s, d: d), Mock(side_effect=lambda s, d: d)
    monkeypatch.setattr(imc.repository, 'registrar', guardar_imc)
    monkeypatch.setattr(salto.repository, 'registrar', guardar_salto)
    return SimpleNamespace(actor=actor, worker=worker, empresa=empresa, cab=cab, detalle_imc=dimc,
        detalle_salto=dsalto, decision=autorizada, tipo=tipo, registrar=registrar, guardar_imc=guardar_imc,
        guardar_salto=guardar_salto, **funciones)


def entrada(modulo, **cambios):
    datos = dict(id_trabajador=1, fecha_evaluacion=FECHA, peso_kg='75.00', observaciones='Nota clínica privada')
    datos.update(dict(talla_m='1.75') if modulo is imc else dict(alcance_pie_cm='220.0', alcance_salto_cm='260.0'))
    datos.update(cambios)
    return (EvaluacionIMCCreate if modulo is imc else EvaluacionSaltoVerticalCreate)(**datos)


def correccion(modulo, **cambios):
    return (EvaluacionIMCUpdate if modulo is imc else EvaluacionSaltoVerticalUpdate)(motivo_correccion='Error de transcripción', **cambios)


def preparar_tipo(e, modulo):
    e.cab.id_tipo_evaluacion = 1 if modulo is imc else 2


@pytest.mark.parametrize('modulo', [imc, salto])
@pytest.mark.parametrize('rol', ['MEDICO_OCUPACIONAL', 'EVALUADOR'])
def test_registro_calculos_dto_notificacion_y_auditoria_atomica(db, entorno, modulo, rol):
    e = entorno
    e.actor.rol.nombre = rol
    salida = modulo.registrar(db, entrada(modulo), actor=e.actor)
    assert salida.evaluacion.id_usuario_registro == 9
    assert (salida.evaluacion.observaciones is None) == (rol == 'EVALUADOR')
    if modulo is imc:
        assert salida.imc == Decimal('24.49') and salida.id_clasificacion == 1
        e.autorizacion.assert_not_called()
    else:
        assert (salida.altura_salto_cm, salida.potencia_pico_w, salida.id_autorizacion) == (Decimal('40.0'), Decimal('3770.50'), 8)
    evento = e.auditar.call_args.args[1]
    assert evento.accion == 'REGISTRAR_EVALUACION' and evento.id_usuario == 9 and evento.detalle is None
    noti = e.notificar.call_args.args[1]
    assert (noti.tipo, noti.estado, noti.intentos, noti.fecha_envio) == ('RESULTADO', 'PENDIENTE', 0, None)
    assert noti.correo_destino == e.worker.correo
    db.commit.assert_called_once()
    db.rollback.assert_not_called()


@pytest.mark.parametrize('modulo', [imc, salto])
def test_mediciones_nuevas_son_independientes(db, entorno, modulo):
    una = modulo.registrar(db, entrada(modulo), actor=entorno.actor)
    otra = modulo.registrar(db, entrada(modulo, peso_kg='80.00'), actor=entorno.actor)
    assert una.id_evaluacion != otra.id_evaluacion and una.peso_kg != otra.peso_kg
    assert entorno.notificar.call_count == 2 and db.commit.call_count == 2


@pytest.mark.parametrize('modulo', [imc, salto])
@pytest.mark.parametrize('problema,codigo', [('admin', 'ACCESO_DENEGADO'), ('actor_inactivo', 'ACCESO_DENEGADO'),
    ('empresa', 'EMPRESA_INACTIVA'), ('trabajador', 'TRABAJADOR_INACTIVO'), ('correo', 'CORREO_NO_VERIFICADO'),
    ('futuro', 'ERROR_VALIDACION'), ('menor', 'ERROR_VALIDACION'), ('ausente', 'TRABAJADOR_NO_ENCONTRADO'),
    ('empresa_ausente', 'EMPRESA_NO_ENCONTRADA'), ('asociacion', 'ACCESO_DENEGADO')])
def test_rechazos_antes_de_insertar(db, entorno, modulo, problema, codigo):
    e = entorno
    datos = entrada(modulo)
    if problema == 'admin': e.actor.rol.nombre = 'ADMINISTRADOR'
    elif problema == 'actor_inactivo': e.actor.activo = False
    elif problema == 'empresa': e.empresa.activo = False
    elif problema == 'trabajador': e.worker.activo = False
    elif problema == 'correo': e.worker.correo_verificado = False
    elif problema == 'futuro': datos.fecha_evaluacion = FECHA + timedelta(days=1)
    elif problema == 'menor': e.worker.fecha_nacimiento = date(2010, 1, 1)
    elif problema == 'ausente': e.worker_buscar.return_value = None
    elif problema == 'empresa_ausente': e.empresa_buscar.return_value = None
    else: e.empresa.id_empresa = 99
    with pytest.raises(AppError) as error:
        modulo.registrar(db, datos, actor=e.actor)
    assert error.value.code == codigo
    e.registrar.assert_not_called()
    e.notificar.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize('caso', ['ausente', 'solapada'])
def test_clasificacion_invalida_impide_imc_parcial(db, entorno, caso):
    if caso == 'ausente': entorno.clase.return_value = None
    else: entorno.clase.side_effect = MultipleResultsFound()
    with pytest.raises(AppError) as error:
        imc.registrar(db, entrada(imc), actor=entorno.actor)
    assert error.value.code == 'CLASIFICACION_NO_DISPONIBLE'
    entorno.registrar.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize('estado,codigo', [(None, 'AUTORIZACION_PENDIENTE'), ('NO_AUTORIZADO', 'SALTO_NO_AUTORIZADO'),
    ('VENCIDO', 'AUTORIZACION_VENCIDA')])
def test_autorizacion_salto_se_reutiliza_y_revierte_rechazo(db, entorno, estado, codigo):
    if estado is None: entorno.autorizacion.return_value = None
    elif estado == 'VENCIDO': entorno.decision.fecha_vencimiento = FECHA
    else: entorno.decision.estado = estado
    with pytest.raises(AppError) as error:
        salto.registrar(db, entrada(salto), actor=entorno.actor)
    assert error.value.code == codigo
    db.rollback.assert_called_once()
    entorno.registrar.assert_not_called()


@pytest.mark.parametrize('modulo', [imc, salto])
def test_catalogo_tipo_incorrecto_no_expone_configuracion(db, entorno, modulo):
    entorno.tipo.return_value = None
    entorno.tipo.side_effect = None
    with pytest.raises(AppError) as error:
        modulo.registrar(db, entrada(modulo), actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (500, 'ERROR_INTERNO')
    entorno.registrar.assert_not_called()


def test_salto_potencia_no_positiva_no_crea_datos(db, entorno):
    with pytest.raises(AppError) as error:
        salto.registrar(db, entrada(salto, peso_kg='20.00', alcance_salto_cm='220.1'), actor=entorno.actor)
    assert error.value.code == 'ERROR_VALIDACION'
    entorno.registrar.assert_not_called()


@pytest.mark.parametrize('modulo', [imc, salto])
def test_correccion_parcial_recalcula_y_conserva_identidad_autorizacion(db, entorno, modulo):
    e = entorno
    preparar_tipo(e, modulo)
    original = e.cab.id_usuario_registro
    nueva = ClasificacionIMC(**dict(CLASIFICACION_RESPUESTA, id_clasificacion=2))
    e.clase.return_value = nueva
    salida = modulo.corregir(db, 1, correccion(modulo, peso_kg='80.00'), actor=e.actor)
    assert salida.id_evaluacion == 1 and salida.evaluacion.id_usuario_registro == original
    assert salida.peso_kg == Decimal('80.00')
    if modulo is imc:
        assert salida.imc == Decimal('26.12') and e.detalle_imc.clasificacion is nueva and salida.id_clasificacion == 2
    else:
        assert salida.potencia_pico_w == Decimal('3997.00') and salida.id_autorizacion == 8
        e.autorizacion.assert_not_called()
    evento = e.auditar.call_args.args[1]
    assert evento.detalle['motivo_correccion'] == 'Error de transcripción'
    assert evento.detalle['cambios']['peso_kg'] == {'antes': '75.00', 'despues': '80.00'}
    assert 'Nota clínica privada' not in evento.model_dump_json()
    assert e.notificar.call_args.args[1].tipo == 'CORRECCION'
    db.commit.assert_called_once()


@pytest.mark.parametrize('modulo', [imc, salto])
def test_correccion_sin_cambios_no_audita_ni_notifica(db, entorno, modulo):
    preparar_tipo(entorno, modulo)
    with pytest.raises(AppError) as error:
        modulo.corregir(db, 1, correccion(modulo, peso_kg='75.00'), actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (400, 'EVALUACION_SIN_CAMBIOS')
    entorno.auditar.assert_not_called()
    entorno.notificar.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize('modulo', [imc, salto])
@pytest.mark.parametrize('rol', ['EVALUADOR', 'MEDICO_OCUPACIONAL'])
def test_propiedad_de_correccion_leida_en_base(db, entorno, modulo, rol):
    preparar_tipo(entorno, modulo)
    entorno.actor.rol.nombre, entorno.cab.id_usuario_registro = rol, 7
    if rol == 'EVALUADOR':
        with pytest.raises(AppError) as error:
            modulo.corregir(db, 1, correccion(modulo, peso_kg='80.00'), actor=entorno.actor)
        assert error.value.code == 'EVALUACION_AJENA'
        entorno.notificar.assert_not_called()
    else:
        assert modulo.corregir(db, 1, correccion(modulo, peso_kg='80.00'), actor=entorno.actor).evaluacion.id_usuario_registro == 7


def test_correccion_salto_valida_mediciones_fusionadas(db, entorno):
    preparar_tipo(entorno, salto)
    with pytest.raises(AppError) as error:
        salto.corregir(db, 1, correccion(salto, alcance_pie_cm='270.0'), actor=entorno.actor)
    assert error.value.code == 'ERROR_VALIDACION'
    entorno.notificar.assert_not_called()


def test_correccion_salto_no_exige_decision_actual_nueva(db, entorno):
    preparar_tipo(entorno, salto)
    entorno.decision.estado = 'NO_AUTORIZADO'
    assert salto.corregir(db, 1, correccion(salto, alcance_salto_cm='265.0'), actor=entorno.actor).id_autorizacion == 8
    entorno.autorizacion.assert_not_called()


@pytest.mark.parametrize('problema,codigo', [('ausente', 'AUTORIZACION_NO_VIGENTE'), ('otra', 'AUTORIZACION_NO_VIGENTE'),
    ('restriccion', 'AUTORIZACION_NO_VIGENTE'), ('vencida', 'AUTORIZACION_VENCIDA'), ('valida', None)])
def test_correccion_fecha_salto_respeta_autorizacion_original(db, entorno, problema, codigo):
    preparar_tipo(entorno, salto)
    nueva_fecha = FECHA + timedelta(seconds=1)
    if problema == 'ausente': entorno.autorizacion.return_value = None
    elif problema == 'otra': entorno.decision.id_autorizacion = 99
    elif problema == 'restriccion': entorno.decision.estado = 'NO_AUTORIZADO'
    elif problema == 'vencida': entorno.decision.fecha_vencimiento = nueva_fecha
    if codigo:
        with pytest.raises(AppError) as error:
            salto.corregir(db, 1, correccion(salto, fecha_evaluacion=nueva_fecha), actor=entorno.actor)
        assert error.value.code == codigo
    else:
        salida = salto.corregir(db, 1, correccion(salto, fecha_evaluacion=nueva_fecha), actor=entorno.actor)
        assert salida.id_autorizacion == 8 and salida.evaluacion.fecha_evaluacion == nueva_fecha


@pytest.mark.parametrize('modulo', [imc, salto])
def test_corregir_observacion_no_copia_contenido_en_auditoria(db, entorno, modulo):
    preparar_tipo(entorno, modulo)
    salida = modulo.corregir(db, 1, correccion(modulo, observaciones=None), actor=entorno.actor)
    assert salida.evaluacion.observaciones is None
    cambios = entorno.auditar.call_args.args[1].detalle['cambios']
    assert cambios == {'observaciones': {'modificada': True}}


@pytest.mark.parametrize('modulo', [imc, salto])
@pytest.mark.parametrize('corregir', [False, True])
@pytest.mark.parametrize('paso', ['auditar', 'notificar', 'commit'])
def test_error_en_unidad_revierte_sin_devolver_exito(db, entorno, modulo, corregir, paso):
    preparar_tipo(entorno, modulo)
    fallo = OperationalError('ficticio', {}, Exception('detalle interno'))
    (db.commit if paso == 'commit' else getattr(entorno, paso)).side_effect = fallo
    with pytest.raises(OperationalError) as error:
        if corregir: modulo.corregir(db, 1, correccion(modulo, peso_kg='80.00'), actor=entorno.actor)
        else: modulo.registrar(db, entrada(modulo), actor=entorno.actor)
    assert error.value is fallo
    db.rollback.assert_called_once()


@pytest.mark.parametrize('modulo', [comun, imc, salto])
@pytest.mark.parametrize('caso', ['valida', 'ausente', 'ajena'])
def test_busquedas_privadas_y_ausencia(db, entorno, modulo, caso):
    if caso == 'ausente':
        for mock in [entorno.cab_buscar, entorno.dimc, entorno.dsalto]: mock.return_value = None
    elif caso == 'ajena': entorno.cab.id_usuario_registro = 7
    if caso == 'valida':
        salida = modulo.buscar_por_id(db, 1, actor=entorno.actor)
        cab = salida if modulo is comun else salida.evaluacion
        assert cab.observaciones is None
    else:
        with pytest.raises(AppError) as error:
            modulo.buscar_por_id(db, 1, actor=entorno.actor)
        assert error.value.code == ('EVALUACION_NO_ENCONTRADA' if caso == 'ausente' else 'ACCESO_DENEGADO')
    db.rollback.assert_called_once()


@pytest.mark.parametrize('rol', ['MEDICO_OCUPACIONAL', 'EVALUADOR'])
def test_listados_e_historial_filtros_conteo_paginacion_y_privacidad(db, entorno, monkeypatch, rol):
    entorno.actor.rol.nombre = rol
    listar, contar = Mock(return_value=[entorno.cab]), Mock(return_value=9)
    monkeypatch.setattr(comun.repository, 'listar', listar)
    monkeypatch.setattr(comun.repository, 'contar', contar)
    filtros, params = EvaluacionFiltros(id_empresa=1), PaginacionParams(page=2, size=5)
    salida = comun.listar(db, filtros, params, actor=entorno.actor)
    assert (salida.page, salida.total, salida.total_pages) == (2, 9, 2)
    criterios = dict(id_empresa=1)
    if rol == 'EVALUADOR': criterios['id_usuario_registro'] = 9
    listar.assert_called_once_with(db, **criterios, offset=5, limit=5, incluir_observaciones=rol == 'MEDICO_OCUPACIONAL')
    contar.assert_called_once_with(db, **criterios)
    assert (salida.items[0].observaciones is None) == (rol == 'EVALUADOR')
    assert comun.historial(db, 1, params, actor=entorno.actor).total == 9


@pytest.mark.parametrize('schema', [EvaluacionIMCUpdate, EvaluacionSaltoVerticalUpdate])
def test_correccion_requiere_motivo_en_contrato_existente(schema):
    with pytest.raises(ValidationError): schema(peso_kg='80.00')


@pytest.mark.parametrize('modulo', [imc, salto])
@pytest.mark.parametrize('problema', ['sin_detalle', 'otro_tipo'])
def test_correccion_objetivo_incompatible_no_escribe(db, entorno, modulo, problema):
    preparar_tipo(entorno, modulo)
    if problema == 'sin_detalle': (entorno.dimc if modulo is imc else entorno.dsalto).return_value = None
    else: entorno.cab.id_tipo_evaluacion = 99
    with pytest.raises(AppError) as error:
        modulo.corregir(db, 1, correccion(modulo, peso_kg='80.00'), actor=entorno.actor)
    assert error.value.code == 'EVALUACION_NO_ENCONTRADA'
    entorno.notificar.assert_not_called()


@pytest.mark.parametrize('modulo', [imc, salto])
def test_correccion_no_admite_fecha_futura(db, entorno, modulo):
    preparar_tipo(entorno, modulo)
    with pytest.raises(AppError) as error:
        modulo.corregir(db, 1, correccion(modulo, fecha_evaluacion=FECHA + timedelta(days=1)), actor=entorno.actor)
    assert error.value.code == 'ERROR_VALIDACION'
    entorno.notificar.assert_not_called()


@pytest.mark.parametrize('modulo', [imc, salto])
def test_correccion_revalida_conjunto_persistido_invalido_para_dto(db, entorno, modulo):
    preparar_tipo(entorno, modulo)
    entorno.cab.observaciones = '   '  # DDL permite este valor externo/legado; el schema no.
    with pytest.raises(AppError) as error:
        modulo.corregir(db, 1, correccion(modulo, peso_kg='80.00'), actor=entorno.actor)
    assert error.value.code == 'ERROR_VALIDACION'
    entorno.notificar.assert_not_called()


def test_correccion_rechaza_potencia_no_positiva(db, entorno):
    preparar_tipo(entorno, salto)
    entorno.detalle_salto.alcance_salto_cm = Decimal('220.1')
    entorno.detalle_salto.altura_salto_cm = Decimal('0.1')
    entorno.detalle_salto.potencia_pico_w = Decimal('1348.57')
    with pytest.raises(AppError) as error:
        salto.corregir(db, 1, correccion(salto, peso_kg='20.00'), actor=entorno.actor)
    assert error.value.code == 'ERROR_VALIDACION'
    entorno.notificar.assert_not_called()


@pytest.mark.parametrize('dia,permitido', [(date(2026, 2, 28), False), (date(2026, 3, 1), True)])
def test_edad_historica_29_febrero(db, entorno, dia, permitido):
    entorno.worker.fecha_nacimiento = date(2008, 2, 29)
    fecha = FECHA.replace(year=dia.year, month=dia.month, day=dia.day)
    if permitido: comun._validar_registro(entorno.worker, fecha)
    else:
        with pytest.raises(AppError) as error: comun._validar_registro(entorno.worker, fecha)
        assert error.value.code == 'ERROR_VALIDACION'


def test_tipo_no_canonico_no_se_acepta_por_collation(db, entorno):
    entorno.tipo.side_effect = None
    entorno.tipo.return_value = TipoEvaluacion(id_tipo_evaluacion=1, codigo='imc')
    with pytest.raises(AppError) as error:
        imc.registrar(db, entrada(imc), actor=entorno.actor)
    assert error.value.code == 'ERROR_INTERNO'


def test_trabajador_desaparece_en_relectura_actual(db, entorno):
    entorno.worker_buscar.side_effect = [entorno.worker, None]
    with pytest.raises(AppError) as error:
        imc.registrar(db, entrada(imc), actor=entorno.actor)
    assert error.value.code == 'TRABAJADOR_NO_ENCONTRADO'


def test_fallo_listado_libera_autorizacion(db, entorno, monkeypatch):
    monkeypatch.setattr(comun.repository, 'listar', Mock(side_effect=RuntimeError('ficticio')))
    with pytest.raises(RuntimeError): comun.listar(db, EvaluacionFiltros(), PaginacionParams(), actor=entorno.actor)
    db.rollback.assert_called_once()
