from datetime import datetime
from unittest.mock import call

from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.enums import EstadoNotificacion
from app.models.notificacion_correo import NotificacionCorreo
from app.repositories import notificacion_correo_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = NotificacionCorreo(id_notificacion=7) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    db.get.assert_called_once_with(NotificacionCorreo, 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = NotificacionCorreo()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, NotificacionCorreo())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("filtros", [
    {}, {"id_evaluacion": 7, "estado": "PENDIENTE", "tipo": "RESULTADO"},
    {"estado": "ERROR", "tipo": "CORRECCION"}, {"estado": "ENVIADO"},
])
def test_listar_por_evaluacion_estado_tipo_y_contar(db, filtros):
    condiciones = []
    if "id_evaluacion" in filtros:
        condiciones.append(NotificacionCorreo.id_evaluacion == filtros["id_evaluacion"])
    if "estado" in filtros:
        condiciones.append(NotificacionCorreo.estado == filtros["estado"])
    if "tipo" in filtros:
        condiciones.append(NotificacionCorreo.tipo == filtros["tipo"])
    db.scalars.return_value.all.return_value = []
    db.scalar.return_value = 0
    assert repo.listar(db, offset=10, limit=5, **filtros) == []
    listado = db.scalars.call_args.args[0]
    if condiciones:
        assert listado.whereclause.compare(and_(*condiciones))
    else:
        assert listado.whereclause is None
    assert [str(c) for c in listado._order_by_clauses] == ["notificacion_correo.fecha_creacion", "notificacion_correo.id_notificacion"]
    assert listado._offset_clause.value == 10 and listado._limit_clause.value == 5
    assert repo.contar(db, **filtros) == 0
    conteo = db.scalar.call_args.args[0]
    if condiciones:
        assert conteo.whereclause.compare(listado.whereclause)
    else:
        assert conteo.whereclause is None
    assert conteo._limit_clause is None and conteo._offset_clause is None
    assert str(conteo.selected_columns[0]) == "count(*)"


def test_pendientes_con_resultados(db):
    entidades = [NotificacionCorreo(id_notificacion=3)]
    db.scalars.return_value.all.return_value = entidades
    db.scalar.return_value = 2
    assert repo.listar(db, estado=EstadoNotificacion.PENDIENTE) is entidades
    assert repo.contar(db, estado=EstadoNotificacion.PENDIENTE) == 2
    db.flush.assert_not_called()


@pytest.mark.parametrize("estado,fecha,error", [
    ("ENVIADO", datetime(2026, 1, 1), None),
    ("ERROR", None, "Error ficticio saneado"), ("PENDIENTE", None, None),
])
def test_actualizar_valores_decididos_por_service(db, estado, fecha, error):
    entidad = NotificacionCorreo(id_evaluacion=7, tipo="CORRECCION", correo_destino="trabajador@example.com")
    assert repo.actualizar(db, entidad, estado=EstadoNotificacion(estado), intentos=2,
                           fecha_envio=fecha, mensaje_error=error) is entidad
    assert entidad.estado == estado and entidad.intentos == 2
    assert entidad.fecha_envio == fecha and entidad.mensaje_error == error
    assert entidad.id_evaluacion == 7 and entidad.tipo == "CORRECCION"
    assert entidad.correo_destino == "trabajador@example.com"
    assert db.mock_calls == [call.flush()]


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, NotificacionCorreo(), estado=EstadoNotificacion.ERROR,
                        intentos=1, fecha_envio=None, mensaje_error="Error ficticio saneado")


def test_lectura_actual_bloqueante_refresca_identidad(db):
    entidad = NotificacionCorreo(id_notificacion=7)
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7, bloquear=True) is entidad
    db.get.assert_called_once_with(NotificacionCorreo, 7, with_for_update=True, populate_existing=True)


def comprobar_condicion(actual, esperada):
    # La agrupación interna de AND puede diferir; se comprueba SQL MySQL y valores.
    from sqlalchemy.dialects import mysql
    real = actual.compile(dialect=mysql.dialect())
    esperado = esperada.compile(dialect=mysql.dialect())
    assert str(real) == str(esperado)
    assert real.params == esperado.params


def disponibles(hasta, max_intentos):
    from sqlalchemy import or_
    return and_(NotificacionCorreo.reserva_token.is_(None), NotificacionCorreo.intentos < max_intentos,
        or_(and_(NotificacionCorreo.estado == "PENDIENTE", NotificacionCorreo.intentos == 0),
            and_(NotificacionCorreo.estado == "ERROR", NotificacionCorreo.tipo_error == "RECUPERABLE",
                 NotificacionCorreo.fecha_ultimo_intento <= hasta)))


def cancelables():
    from sqlalchemy import or_
    return and_(NotificacionCorreo.reserva_token.is_(None), or_(
        NotificacionCorreo.estado == "PENDIENTE",
        and_(NotificacionCorreo.estado == "ERROR", NotificacionCorreo.tipo_error == "RECUPERABLE")))


@pytest.mark.parametrize("bloquear", [False, True])
@pytest.mark.parametrize("tipo", ["disponibles", "cancelables", "vencidas"])
def test_selecciones_acotadas_predicados_y_lectura_actual(db, bloquear, tipo):
    corte = datetime(2026, 12, 3, 12)
    db.scalars.return_value.all.return_value = []
    if tipo == "disponibles":
        resultado = repo.listar_disponibles(db, hasta=corte, max_intentos=3, limit=4, bloquear=bloquear)
        esperado = disponibles(corte, 3)
    elif tipo == "cancelables":
        resultado = repo.listar_cancelables(db, 7, limit=4, bloquear=bloquear)
        esperado = and_(NotificacionCorreo.id_evaluacion == 7, cancelables())
    else:
        resultado = repo.listar_reservas_vencidas(db, corte, limit=4, bloquear=bloquear)
        esperado = and_(NotificacionCorreo.estado == "PROCESANDO", NotificacionCorreo.fecha_ultimo_intento <= corte)
    assert resultado == []
    consulta = db.scalars.call_args.args[0]
    comprobar_condicion(consulta.whereclause, esperado)
    assert consulta._limit_clause.value == 4 and consulta._offset_clause is None
    assert [str(col) for col in consulta._order_by_clauses] == ["notificacion_correo.fecha_ultimo_intento", "notificacion_correo.id_notificacion"]
    assert (consulta._for_update_arg is not None) == bloquear
    assert bool(consulta.get_execution_options().get("populate_existing")) == bloquear
    assert db.mock_calls == [call.scalars(consulta), call.scalars().all()]


@pytest.mark.parametrize("ids", [[], [1, 2]])
def test_cancelacion_limitada_por_ids_evaluacion_y_estado(db, ids):
    db.execute.return_value.rowcount = len(ids)
    assert repo.cancelar(db, ids, id_evaluacion=7) == len(ids)
    consulta = db.execute.call_args.args[0]
    esperado = and_(NotificacionCorreo.id_notificacion.in_(ids), NotificacionCorreo.id_evaluacion == 7, cancelables())
    comprobar_condicion(consulta.whereclause, esperado)
    assert {col.key: valor.value for col, valor in consulta._values.items()} == {"estado": "CANCELADO", "tipo_error": None}
    assert consulta.get_execution_options()["synchronize_session"] is False
    assert db.mock_calls == [call.execute(consulta)]


@pytest.mark.parametrize("afectadas", [0, 1])
def test_reserva_condicional_incrementa_sin_reiniciar_presupuesto(db, afectadas):
    fecha = datetime(2026, 12, 3, 12)
    corte = datetime(2026, 12, 3, 11, 59)
    db.execute.return_value.rowcount = afectadas
    assert repo.reservar(db, 7, reserva_token="a" * 32, fecha_intento=fecha,
                        reintentar_hasta=corte, max_intentos=3) == afectadas
    consulta = db.execute.call_args.args[0]
    comprobar_condicion(consulta.whereclause, and_(NotificacionCorreo.id_notificacion == 7, disponibles(corte, 3)))
    valores = {col.key: valor for col, valor in consulta._values.items()}
    assert valores.pop("intentos").compare(NotificacionCorreo.intentos + 1)
    assert {k: v.value for k, v in valores.items()} == dict(estado="PROCESANDO", reserva_token="a" * 32,
        fecha_ultimo_intento=fecha, tipo_error=None, mensaje_error=None, fecha_envio=None)
    assert db.mock_calls == [call.execute(consulta)]


@pytest.mark.parametrize("estado,fecha,tipo_error", [
    ("ENVIADO", datetime(2026, 12, 3, 12), None),
    ("ERROR", None, "RECUPERABLE"), ("ERROR", None, "PERMANENTE"), ("ERROR", None, "INCIERTO"),
])
@pytest.mark.parametrize("afectadas", [0, 1])
def test_finalizacion_exige_pk_token_estado_y_vigencia(db, estado, fecha, tipo_error, afectadas):
    corte = datetime(2026, 12, 3, 11, 58)
    db.execute.return_value.rowcount = afectadas
    assert repo.actualizar_reserva(db, 7, reserva_token="b" * 32, vigente_desde=corte,
        estado=estado, fecha_envio=fecha, mensaje_error=None, tipo_error=tipo_error) == afectadas
    consulta = db.execute.call_args.args[0]
    assert consulta.whereclause.compare(and_(NotificacionCorreo.id_notificacion == 7,
        NotificacionCorreo.estado == "PROCESANDO", NotificacionCorreo.reserva_token == "b" * 32,
        NotificacionCorreo.fecha_ultimo_intento > corte))
    assert {k.key: v.value for k, v in consulta._values.items()} == dict(estado=estado,
        fecha_envio=fecha, mensaje_error=None, tipo_error=tipo_error, reserva_token=None)
    assert consulta.get_execution_options()["synchronize_session"] is False
    assert db.mock_calls == [call.execute(consulta)]


@pytest.mark.parametrize("estado", ["PENDIENTE", "CANCELADO", "PROCESANDO"])
def test_finalizacion_no_reabre_ni_cancela_reserva(db, estado):
    with pytest.raises(ValueError):
        repo.actualizar_reserva(db, 7, reserva_token="a" * 32, vigente_desde=datetime(2026, 12, 3),
            estado=estado, fecha_envio=None, mensaje_error=None, tipo_error=None)
    assert db.mock_calls == []


@pytest.mark.parametrize("afectadas", [0, 1])
def test_recuperacion_condicional_no_inventa_otro_intento(db, afectadas):
    corte = datetime(2026, 12, 3, 11, 58)
    db.execute.return_value.rowcount = afectadas
    assert repo.marcar_interrumpida(db, 7, reserva_token="a" * 32, hasta=corte,
                                   mensaje_error="Resultado no confirmado") == afectadas
    consulta = db.execute.call_args.args[0]
    assert consulta.whereclause.compare(and_(NotificacionCorreo.id_notificacion == 7,
        NotificacionCorreo.estado == "PROCESANDO", NotificacionCorreo.reserva_token == "a" * 32,
        NotificacionCorreo.fecha_ultimo_intento <= corte))
    assert {k.key: v.value for k, v in consulta._values.items()} == dict(estado="ERROR", tipo_error="INCIERTO",
        reserva_token=None, mensaje_error="Resultado no confirmado")
    assert db.mock_calls == [call.execute(consulta)]


@pytest.mark.parametrize("operacion", ["cancelar", "reservar", "actualizar_reserva", "marcar_interrumpida"])
def test_escrituras_condicionales_propagan_error_sin_control_transaccional(db, operacion):
    error = IntegrityError("sintético", {}, Exception("sintético"))
    db.execute.side_effect = error
    argumentos = {
        "cancelar": ([7], {"id_evaluacion": 8}),
        "reservar": (7, dict(reserva_token="a" * 32, fecha_intento=datetime(2026, 12, 3),
                            reintentar_hasta=datetime(2026, 12, 3), max_intentos=3)),
        "actualizar_reserva": (7, dict(reserva_token="a" * 32, vigente_desde=datetime(2026, 12, 3),
            estado="ERROR", fecha_envio=None, mensaje_error=None, tipo_error="INCIERTO")),
        "marcar_interrumpida": (7, dict(reserva_token="a" * 32, hasta=datetime(2026, 12, 3), mensaje_error="Sin confirmar")),
    }
    identificador, kwargs = argumentos[operacion]
    with pytest.raises(IntegrityError) as capturada:
        getattr(repo, operacion)(db, identificador, **kwargs)
    assert capturada.value is error
    db.flush.assert_not_called()


@pytest.mark.parametrize("estado", ["PROCESANDO", "ENVIADO", "CANCELADO"])
def test_actualizar_generico_no_modifica_reservas_ni_terminales(db, estado):
    with pytest.raises(ValueError):
        repo.actualizar(db, NotificacionCorreo(estado=estado), estado="ERROR", intentos=1,
                        fecha_envio=None, mensaje_error=None)
    assert db.mock_calls == []


@pytest.mark.parametrize("destino", ["PROCESANDO", "CANCELADO"])
def test_actualizar_generico_rechaza_destinos_nuevos(db, destino):
    with pytest.raises(ValueError):
        repo.actualizar(db, NotificacionCorreo(estado="PENDIENTE"), estado=destino,
                        intentos=0, fecha_envio=None, mensaje_error=None)
    assert db.mock_calls == []


def test_actualizar_legado_limpia_clasificacion_al_salir_de_error(db):
    anterior = datetime(2026, 12, 3, 12)
    entidad = NotificacionCorreo(estado="ERROR", intentos=1, tipo_error="RECUPERABLE", fecha_ultimo_intento=anterior)
    repo.actualizar(db, entidad, estado="PENDIENTE", intentos=1, fecha_envio=None, mensaje_error=None)
    assert entidad.tipo_error is None and entidad.fecha_ultimo_intento == anterior
    assert entidad.intentos == 1 and db.mock_calls == [call.flush()]


def test_contexto_proyecta_solo_ids(db):
    db.execute.return_value.one_or_none.return_value=(7,8,9)
    assert repo.buscar_contexto(db,1)==(7,8,9)
    consulta=db.execute.call_args.args[0]
    assert [c.name for c in consulta.selected_columns]==['id_evaluacion','id_trabajador','id_empresa']
    assert consulta.whereclause.compare(NotificacionCorreo.id_notificacion==1)


@pytest.mark.parametrize('criterio',[{'id_evaluacion':7},{'id_trabajador':8}])
@pytest.mark.parametrize('existe',[False,True])
def test_guardia_activa_proyecta_id_y_usa_lectura_actual(db,criterio,existe):
    db.scalar.return_value=1 if existe else None
    assert repo.existe_procesando(db,**criterio)==existe
    consulta=db.scalar.call_args.args[0]
    assert consulta._for_update_arg is not None and consulta._limit_clause.value==1
    assert list(consulta.selected_columns)[0].name=='id_notificacion'
    assert 'PROCESANDO' in consulta.compile().params.values()


@pytest.mark.parametrize('existe',[False,True])
def test_historia_confirmada_o_incierta_se_lee_actual(db,existe):
    db.scalar.return_value=1 if existe else None
    assert repo.existe_envio_o_incierto(db,7)==existe
    consulta=db.scalar.call_args.args[0]
    assert consulta._for_update_arg is not None and consulta._limit_clause.value==1
    assert {'ENVIADO','ERROR','INCIERTO',7}<=set(consulta.compile().params.values())


def test_cancelacion_destino_con_ids_trabajador_y_correo(db):
    db.scalars.return_value.all.return_value=[1,2]
    assert repo.listar_cancelables_destino(db,8,'anterior@example.com',limit=4)==[1,2]
    seleccion=db.scalars.call_args.args[0]
    assert seleccion._for_update_arg is not None and seleccion._limit_clause.value==4
    assert 'anterior@example.com' in seleccion.compile().params.values()
    db.execute.return_value.rowcount=2
    assert repo.cancelar_destino(db,[1,2],id_trabajador=8,correo='anterior@example.com')==2
    consulta=db.execute.call_args.args[0]
    assert consulta.get_execution_options()['synchronize_session'] is False
    assert {c.key:v.value for c,v in consulta._values.items()}=={'estado':'CANCELADO','tipo_error':None}
    assert 'anterior@example.com' in consulta.compile().params.values()
    assert 8 in consulta.compile().params.values()


@pytest.fixture(autouse=True)
def exclusion_del_caso():
    from app.utils.exclusion_notificaciones import GuardiaNotificaciones
    with GuardiaNotificaciones() as guardia:
        yield guardia
