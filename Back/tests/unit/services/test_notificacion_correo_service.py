from datetime import timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.notificacion_correo import NotificacionCorreo
from app.models.enums import TipoNotificacion
from app.schemas.paginacion import PaginacionParams
from app.services import notificacion_correo_service as s
from tests.unit.datos import FECHA, IMC_RESPUESTA
from app.schemas.evaluacion_imc import EvaluacionIMCResponse


@pytest.fixture
def entorno(db, monkeypatch):
    config = Settings(_env_file=None, DB_USER='sintetico')
    actor = SimpleNamespace(id_usuario=7)
    empresa = SimpleNamespace(activo=True)
    trabajador = SimpleNamespace(activo=True, correo_verificado=True, correo='persona@empresa.pe', nombres='Persona', apellidos='Sintética')
    n = NotificacionCorreo(id_notificacion=1, id_evaluacion=1, correo_destino=trabajador.correo, asunto='Resultados',
        tipo='RESULTADO', estado='PROCESANDO', intentos=1, reserva_token='a'*32,
        fecha_ultimo_intento=FECHA, fecha_creacion=FECHA, fecha_envio=None, mensaje_error=None)
    funciones = dict(autorizar=Mock(return_value=actor), bloquear=Mock(return_value=(empresa, trabajador, object(), n)),
        auditar=Mock(), reservar=Mock(return_value=1), finalizar=Mock(return_value=1), recuperar=Mock(return_value=1),
        buscar=Mock(return_value=n), resultado=Mock(return_value=EvaluacionIMCResponse(**IMC_RESPUESTA)))
    monkeypatch.setattr(s, 'get_settings', lambda: config)
    monkeypatch.setattr(s, 'ahora_peru', lambda: (FECHA+timedelta(seconds=60)).replace(tzinfo=timezone(timedelta(hours=-5))))
    for nombre, destino in [('autorizar','autorizar_actor'),('bloquear','_bloquear'),('auditar','_auditar'),('resultado','_resultado')]:
        monkeypatch.setattr(s, destino, funciones[nombre])
    for nombre, destino in [('reservar','reservar'),('finalizar','actualizar_reserva'),('recuperar','marcar_interrumpida'),('buscar','buscar_por_id')]:
        monkeypatch.setattr(s.repository, destino, funciones[nombre])
    return SimpleNamespace(n=n, worker=trabajador, empresa=empresa, actor=actor, config=config, **funciones)


def test_reserva_dto_privado_y_token_seguro(db, entorno):
    e=entorno
    dto=s.reservar(db,1,actor=e.actor)
    token=e.reservar.call_args.kwargs['reserva_token']
    assert len(token)==32 and int(token,16)>=0 and dto.reserva_token.get_secret_value()==token
    assert dto.resultado.imc==entorno.resultado.return_value.imc
    texto=dto.model_dump_json()+repr(dto)
    assert token not in texto and e.worker.correo not in texto and 'resultado' not in dto.model_dump()
    assert dto.resultado is not e.n
    assert e.reservar.call_args.kwargs['max_intentos']==3
    db.commit.assert_called_once()


@pytest.mark.parametrize('problema', ['empresa','trabajador','sin_verificar','correo','conflicto'])
def test_reserva_invalida_revierte(db, entorno, problema):
    if problema=='empresa': entorno.empresa.activo=False
    if problema=='trabajador': entorno.worker.activo=False
    if problema=='sin_verificar': entorno.worker.correo_verificado=False
    if problema=='correo': entorno.worker.correo='otro@empresa.pe'
    if problema=='conflicto': entorno.reservar.return_value=0
    with pytest.raises(AppError): s.reservar(db,1,actor=entorno.actor)
    db.rollback.assert_called_once();db.commit.assert_not_called()


@pytest.mark.parametrize('tipo', [None,'RECUPERABLE','PERMANENTE','INCIERTO'])
def test_resultados_solo_mensajes_permitidos(db, entorno, tipo):
    e=entorno
    salida=s.confirmar_envio(db,1,SecretStr('a'*32),actor=e.actor) if tipo is None else s.registrar_fallo(db,1,SecretStr('a'*32),tipo,actor=e.actor)
    datos=e.finalizar.call_args.kwargs
    assert datos['estado']==('ENVIADO' if tipo is None else 'ERROR')
    assert (datos['fecha_envio'] is not None)==(tipo is None)
    assert datos['mensaje_error']==(None if tipo is None else s.MENSAJES[tipo])
    assert 'reserva_token' not in salida.model_dump()
    assert datos['vigente_desde']==FECHA-timedelta(seconds=60)
    db.commit.assert_called_once()


@pytest.mark.parametrize('problema', ['estado','token','formato','caducado'])
def test_confirmacion_invalida_sin_commit(db, entorno, problema):
    token='a'*32
    if problema=='estado': entorno.n.estado='ERROR'
    if problema=='token': token='b'*32
    if problema=='formato': token='no valido'
    if problema=='caducado': entorno.finalizar.return_value=0
    with pytest.raises(AppError) as error: s.confirmar_envio(db,1,SecretStr(token),actor=entorno.actor)
    assert error.value.code=='RESERVA_NO_VIGENTE'
    db.rollback.assert_called_once();db.commit.assert_not_called()


@pytest.mark.parametrize('tipo', ['texto SMTP secreto',None,7])
def test_clasificacion_arbitraria_no_interpretada(db, entorno, tipo):
    with pytest.raises(AppError) as error:s.registrar_fallo(db,1,SecretStr('a'*32),tipo,actor=entorno.actor)
    assert error.value.code=='ERROR_VALIDACION' and 'secreto' not in error.value.message
    entorno.bloquear.assert_not_called()


@pytest.mark.parametrize('problema', ['ninguno','estado','vigente'])
def test_recuperacion_condicional_y_corte_exacto(db, entorno, problema):
    if problema=='estado': entorno.n.estado='ENVIADO'
    if problema=='vigente': entorno.recuperar.return_value=0
    if problema=='ninguno':
        s.recuperar(db,1,actor=entorno.actor)
        assert entorno.recuperar.call_args.kwargs['hasta']==FECHA-timedelta(seconds=60)
        db.commit.assert_called_once()
    else:
        with pytest.raises(AppError):s.recuperar(db,1,actor=entorno.actor)
        db.rollback.assert_called_once();db.commit.assert_not_called()


@pytest.mark.parametrize('funcion', [s.listar_disponibles,s.listar_vencidas])
def test_listados_actuales_materializados(db, entorno, monkeypatch, funcion):
    mock=Mock(return_value=[entorno.n])
    monkeypatch.setattr(s.repository,'listar_disponibles' if funcion is s.listar_disponibles else 'listar_reservas_vencidas',mock)
    salida=funcion(db,PaginacionParams(size=4),actor=entorno.actor)
    assert len(salida)==1 and 'reserva_token' not in salida[0].model_dump()
    assert mock.call_args.kwargs['bloquear'] and mock.call_args.kwargs['limit']==4
    db.rollback.assert_called_once();db.commit.assert_not_called()


@pytest.mark.parametrize('paso', ['autorizar','bloquear','resultado','auditar','commit'])
def test_reserva_revierte_fallos_sin_exito(db, entorno, paso):
    (db.commit if paso=='commit' else getattr(entorno,paso)).side_effect=RuntimeError('sintético')
    with pytest.raises(RuntimeError):s.reservar(db,1,actor=entorno.actor)
    db.rollback.assert_called_once()


@pytest.mark.parametrize('incierto',[False,True])
def test_correccion_cancela_lotes_sin_commit(db, monkeypatch, incierto):
    monkeypatch.setattr(s.repository,'existe_procesando',Mock(return_value=False))
    monkeypatch.setattr(s.repository,'existe_envio_o_incierto',Mock(return_value=incierto))
    monkeypatch.setattr(s.repository,'listar_cancelables',Mock(side_effect=[[SimpleNamespace(id_notificacion=1)],[]]))
    monkeypatch.setattr(s.repository,'cancelar',Mock(return_value=1))
    tipo,n=s.preparar_correccion(db,7)
    assert tipo==(TipoNotificacion.CORRECCION if incierto else TipoNotificacion.RESULTADO) and n==1
    db.commit.assert_not_called();db.rollback.assert_not_called()


def test_procesamiento_activo_rechaza_aunque_caduco(db,monkeypatch):
    monkeypatch.setattr(s.repository,'existe_procesando',Mock(return_value=True))
    with pytest.raises(AppError) as error:s.exigir_sin_procesamiento(db,id_trabajador=1)
    assert error.value.code=='ENVIO_EN_PROCESO'


@pytest.mark.parametrize('perdida',[False,True])
def test_cancelacion_de_destino_acotada(db,monkeypatch,perdida):
    monkeypatch.setattr(s.repository,'existe_procesando',Mock(return_value=False))
    monkeypatch.setattr(s.repository,'listar_cancelables_destino',Mock(side_effect=[[1,2],[]]))
    cancelar=Mock(return_value=1 if perdida else 2)
    monkeypatch.setattr(s.repository,'cancelar_destino',cancelar)
    if perdida:
        with pytest.raises(AppError):s.cancelar_por_cambio_correo(db,1,'antiguo@empresa.pe')
    else: assert s.cancelar_por_cambio_correo(db,1,'antiguo@empresa.pe')==2
    assert cancelar.call_args.kwargs==dict(id_trabajador=1,correo='antiguo@empresa.pe')
    db.commit.assert_not_called();db.rollback.assert_not_called()


@pytest.mark.parametrize('funcion',[s.confirmar_envio,s.recuperar,s.listar_disponibles,s.listar_vencidas])
def test_autorizacion_rechazada_revierte_operaciones(db,entorno,funcion):
    entorno.autorizar.side_effect=AppError(403,'Acceso denegado','ACCESO_DENEGADO')
    argumento=PaginacionParams() if funcion in [s.listar_disponibles,s.listar_vencidas] else 1
    with pytest.raises(AppError):
        if funcion is s.confirmar_envio:funcion(db,argumento,SecretStr('a'*32),actor=entorno.actor)
        else:funcion(db,argumento,actor=entorno.actor)
    db.rollback.assert_called_once();db.commit.assert_not_called()


def test_cancelacion_correccion_no_progreso_no_bucle(db,monkeypatch):
    monkeypatch.setattr(s.repository,'existe_procesando',Mock(return_value=False))
    monkeypatch.setattr(s.repository,'existe_envio_o_incierto',Mock(return_value=False))
    monkeypatch.setattr(s.repository,'listar_cancelables',Mock(return_value=[SimpleNamespace(id_notificacion=1)]))
    monkeypatch.setattr(s.repository,'cancelar',Mock(return_value=0))
    with pytest.raises(AppError):s.preparar_correccion(db,7)


@pytest.mark.parametrize('problema',['ausente','empresa','trabajador','cabecera','notificacion','empresa_cambiada','trabajador_cambiado','evaluacion_cambiada'])
def test_contexto_exige_asociaciones_actuales(db,monkeypatch,problema):
    monkeypatch.setattr(s.repository,'buscar_contexto',Mock(return_value=None if problema=='ausente' else (1,2,3)))
    empresa=SimpleNamespace(id_empresa=3)
    trabajador=SimpleNamespace(id_empresa=9 if problema=='empresa_cambiada' else 3)
    cab=SimpleNamespace(id_trabajador=9 if problema=='trabajador_cambiado' else 2)
    noti=SimpleNamespace(id_evaluacion=9 if problema=='evaluacion_cambiada' else 1)
    monkeypatch.setattr(s.empresa_repository,'buscar_por_id',Mock(return_value=None if problema=='empresa' else empresa))
    monkeypatch.setattr(s.trabajador_repository,'buscar_por_id',Mock(return_value=None if problema=='trabajador' else trabajador))
    monkeypatch.setattr(s.evaluacion_repository,'buscar_por_id',Mock(return_value=None if problema=='cabecera' else cab))
    monkeypatch.setattr(s.repository,'buscar_por_id',Mock(return_value=None if problema=='notificacion' else noti))
    with pytest.raises(AppError):s._bloquear(db,1)


@pytest.mark.parametrize('codigo',[None,'OTRO','IMC','SALTO_VERTICAL'])
def test_resultado_ausente_no_se_renderiza(db,monkeypatch,codigo):
    from tests.unit.datos import EVALUACION_RESPUESTA
    cab=SimpleNamespace(**EVALUACION_RESPUESTA)
    monkeypatch.setattr(s.tipo_evaluacion_repository,'buscar_por_id',Mock(return_value=None if codigo is None else SimpleNamespace(codigo=codigo)))
    monkeypatch.setattr(s.evaluacion_imc_repository,'buscar_por_evaluacion',Mock(return_value=None))
    monkeypatch.setattr(s.evaluacion_salto_vertical_repository,'buscar_por_evaluacion',Mock(return_value=None))
    with pytest.raises(AppError) as error:s._resultado(db,cab)
    assert error.value.code=='RESULTADO_NO_DISPONIBLE'


@pytest.mark.parametrize('operacion',['reserva','confirmar','fallo','recuperar','listar','vencidas'])
def test_comandos_automaticos_no_dependen_de_cuentas(db,entorno,operacion):
    e=entorno
    if operacion=='reserva':s.reservar(db,1)
    elif operacion=='confirmar':s.confirmar_envio(db,1,SecretStr('a'*32))
    elif operacion=='fallo':s.registrar_fallo(db,1,SecretStr('a'*32),'RECUPERABLE')
    elif operacion=='recuperar':s.recuperar(db,1)
    else:
        e.n.estado='PROCESANDO'
        e.n.reserva_token='a'*32
        nombre='listar_disponibles' if operacion=='listar' else 'listar_reservas_vencidas'
        from unittest.mock import patch
        with patch.object(s.repository,nombre,return_value=[e.n]):
            (s.listar_disponibles if operacion=='listar' else s.listar_vencidas)(db,PaginacionParams())
    e.autorizar.assert_not_called()


@pytest.mark.parametrize('automatico',[False,True])
def test_auditoria_origen_seguro_sin_token(db,entorno,monkeypatch,automatico):
    s.reservar(db,1,actor=None if automatico else entorno.actor)
    assert entorno.auditar.call_args.args[1] is (None if automatico else entorno.actor)


@pytest.mark.parametrize('valor',['ACEPTADO','RECUPERABLE','PERMANENTE','INCIERTO'])
def test_resultado_smtp_reutiliza_finalizacion_existente(db,entorno,valor):
    s.registrar_resultado_smtp(db,1,SecretStr('a'*32),valor)
    assert entorno.finalizar.call_args.kwargs['estado']==('ENVIADO' if valor=='ACEPTADO' else 'ERROR')
    entorno.autorizar.assert_not_called()


@pytest.mark.parametrize('valor',[None,'excepcion con secretos',5])
def test_resultado_smtp_invalido_no_persiste(db,entorno,valor):
    with pytest.raises(AppError):s.registrar_resultado_smtp(db,1,SecretStr('a'*32),valor)
    entorno.finalizar.assert_not_called();db.rollback.assert_called_once()


@pytest.fixture(autouse=True)
def exclusion_del_caso():
    from app.utils.exclusion_notificaciones import GuardiaNotificaciones
    with GuardiaNotificaciones() as guardia:
        yield guardia
