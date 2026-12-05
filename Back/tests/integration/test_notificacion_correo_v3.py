"""Preparado para V3: ejecutar solo tras confirmar ALTER manual en ambas bases."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, with_loader_criteria

from app.models.notificacion_correo import NotificacionCorreo
from app.repositories import notificacion_correo_repository as repo
from tests.integration.datos import evaluacion, notificacion


@pytest.fixture
def lote(db, datos):
    cabecera = evaluacion(db, datos)
    identificador = cabecera.id_evaluacion

    def acotar_consultas(contexto):
        if contexto.is_select:
            contexto.statement = contexto.statement.options(with_loader_criteria(
                NotificacionCorreo, lambda entidad: entidad.id_evaluacion == identificador))

    event.listen(db, "do_orm_execute", acotar_consultas)
    try:
        yield cabecera
    finally:
        event.remove(db, "do_orm_execute", acotar_consultas)


def crear(db, datos, lote, **cambios):
    fila = notificacion(db, datos, lote)
    for campo, valor in cambios.items():  # Campos controlados exclusivamente por estas pruebas.
        setattr(fila, campo, valor)
    db.flush()
    return fila


@pytest.mark.parametrize("estado", ["PENDIENTE", "ERROR", "ENVIADO"])
def test_legado_conserva_nulos_sin_backfill(db, datos, lote, estado):
    fila = crear(db, datos, lote, estado=estado, intentos=255,
                 fecha_envio=datos.fecha if estado == "ENVIADO" else None)
    db.refresh(fila)
    assert fila.estado == estado and fila.intentos == 255
    assert fila.fecha_ultimo_intento is None and fila.reserva_token is None and fila.tipo_error is None


@pytest.mark.parametrize("cambios", [
    {"estado": "PROCESANDO", "intentos": 1},
    {"estado": "PROCESANDO", "intentos": 1, "reserva_token": "a" * 32},
    {"estado": "PROCESANDO", "reserva_token": "a" * 32, "fecha_ultimo_intento": "fecha"},
    {"estado": "PENDIENTE", "reserva_token": "a" * 32},
    {"estado": "CANCELADO", "tipo_error": "RECUPERABLE"},
    {"estado": "ENVIADO"},
    {"estado": "CANCELADO", "fecha_envio": "fecha"},
])
def test_checks_v3_rechazan_combinaciones_invalidas(db, datos, lote, cambios):
    fila = notificacion(db, datos, lote)
    for campo, valor in cambios.items():
        setattr(fila, campo, datos.fecha if valor == "fecha" else valor)
    with pytest.raises(OperationalError) as error:
        db.flush()
    assert error.value.orig.args[0] == 3819
    db.rollback()


def test_seleccion_intervalo_presupuesto_y_errores_desconocidos(db, datos, lote):
    corte = datos.fecha
    nuevo = crear(db, datos, lote)
    legado = crear(db, datos, lote, intentos=1)
    candidatos = {nuevo.id_notificacion}
    for desplazamiento in [-1, 0, 1]:
        fila = crear(db, datos, lote, estado="ERROR", intentos=1, tipo_error="RECUPERABLE",
                     fecha_ultimo_intento=corte + timedelta(seconds=desplazamiento))
        if desplazamiento <= 0:
            candidatos.add(fila.id_notificacion)
    for tipo in [None, "PERMANENTE", "INCIERTO"]:
        crear(db, datos, lote, estado="ERROR", intentos=1, tipo_error=tipo, fecha_ultimo_intento=corte)
    crear(db, datos, lote, estado="ERROR", intentos=1, tipo_error="RECUPERABLE")
    crear(db, datos, lote, estado="ERROR", intentos=3, tipo_error="RECUPERABLE", fecha_ultimo_intento=corte)
    assert {fila.id_notificacion for fila in repo.listar_disponibles(db, hasta=corte, max_intentos=3)} == candidatos
    assert legado.id_notificacion not in candidatos


def test_reserva_finalizacion_y_token_antiguo(db, datos, lote):
    fila = crear(db, datos, lote)
    identificador = fila.id_notificacion
    token, siguiente = uuid4().hex, uuid4().hex
    assert repo.reservar(db, identificador, reserva_token=token, fecha_intento=datos.fecha,
                        reintentar_hasta=datos.fecha-timedelta(seconds=60), max_intentos=3) == 1
    actual = repo.buscar_por_id(db, identificador, bloquear=True)
    assert actual is fila and actual.estado == "PROCESANDO" and actual.intentos == 1
    assert repo.cancelar(db, [identificador], id_evaluacion=lote.id_evaluacion) == 0
    assert repo.actualizar_reserva(db, identificador, reserva_token=siguiente, vigente_desde=datos.fecha-timedelta(seconds=120),
        estado="ENVIADO", fecha_envio=datos.fecha, mensaje_error=None, tipo_error=None) == 0
    assert repo.actualizar_reserva(db, identificador, reserva_token=token, vigente_desde=datos.fecha-timedelta(seconds=120),
        estado="ERROR", fecha_envio=None, mensaje_error="Rechazo recuperable sintético", tipo_error="RECUPERABLE") == 1
    assert repo.reservar(db, identificador, reserva_token=siguiente, fecha_intento=datos.fecha+timedelta(seconds=59),
                        reintentar_hasta=datos.fecha-timedelta(seconds=1), max_intentos=3) == 0
    assert repo.reservar(db, identificador, reserva_token=siguiente, fecha_intento=datos.fecha+timedelta(seconds=60),
                        reintentar_hasta=datos.fecha, max_intentos=3) == 1
    assert repo.actualizar_reserva(db, identificador, reserva_token=token, vigente_desde=datos.fecha,
        estado="ENVIADO", fecha_envio=datos.fecha, mensaje_error=None, tipo_error=None) == 0
    assert repo.actualizar_reserva(db, identificador, reserva_token=siguiente, vigente_desde=datos.fecha,
        estado="ENVIADO", fecha_envio=datos.fecha+timedelta(seconds=61), mensaje_error=None, tipo_error=None) == 1
    actual = repo.buscar_por_id(db, identificador, bloquear=True)
    assert actual.estado == "ENVIADO" and actual.intentos == 2 and actual.reserva_token is None
    assert actual.fecha_ultimo_intento == datos.fecha+timedelta(seconds=60)
    assert repo.cancelar(db, [identificador], id_evaluacion=lote.id_evaluacion) == 0


def test_vencimiento_exacto_no_confirma_y_recuperacion_no_reenvia(db, datos, lote):
    fila = crear(db, datos, lote)
    identificador = fila.id_notificacion
    token = uuid4().hex
    repo.reservar(db, identificador, reserva_token=token, fecha_intento=datos.fecha,
                 reintentar_hasta=datos.fecha-timedelta(seconds=60), max_intentos=3)
    assert [f.id_notificacion for f in repo.listar_reservas_vencidas(db, datos.fecha)] == [identificador]
    assert repo.listar_reservas_vencidas(db, datos.fecha-timedelta(seconds=1)) == []
    assert repo.actualizar_reserva(db, identificador, reserva_token=token, vigente_desde=datos.fecha,
        estado="ENVIADO", fecha_envio=datos.fecha, mensaje_error=None, tipo_error=None) == 0
    assert repo.marcar_interrumpida(db, identificador, reserva_token="0" * 32, hasta=datos.fecha,
                                   mensaje_error="Sin confirmación") == 0
    assert repo.marcar_interrumpida(db, identificador, reserva_token=token, hasta=datos.fecha,
                                   mensaje_error="Sin confirmación") == 1
    actual = repo.buscar_por_id(db, identificador, bloquear=True)
    assert (actual.estado, actual.tipo_error, actual.reserva_token) == ("ERROR", "INCIERTO", None)
    assert actual.intentos == 1 and actual.fecha_ultimo_intento == datos.fecha
    assert repo.listar_disponibles(db, hasta=datos.fecha+timedelta(days=1), max_intentos=3) == []
    assert repo.actualizar_reserva(db, identificador, reserva_token=token, vigente_desde=datos.fecha-timedelta(seconds=120),
        estado="ENVIADO", fecha_envio=datos.fecha, mensaje_error=None, tipo_error=None) == 0


def test_cancelacion_acotada_preserva_terminales_y_otras_evaluaciones(db, datos, lote):
    pendiente = crear(db, datos, lote)
    error = crear(db, datos, lote, estado="ERROR", tipo_error="RECUPERABLE", intentos=1, fecha_ultimo_intento=datos.fecha)
    enviada = crear(db, datos, lote, estado="ENVIADO", fecha_envio=datos.fecha, intentos=1)
    incierta = crear(db, datos, lote, estado="ERROR", tipo_error="INCIERTO", intentos=1, fecha_ultimo_intento=datos.fecha)
    otra = notificacion(db, datos, evaluacion(db, datos))
    propios = [pendiente.id_notificacion, error.id_notificacion]
    assert {f.id_notificacion for f in repo.listar_cancelables(db, lote.id_evaluacion)} == set(propios)
    assert repo.cancelar(db, [], id_evaluacion=lote.id_evaluacion) == 0
    assert repo.cancelar(db, propios+[enviada.id_notificacion, incierta.id_notificacion, otra.id_notificacion],
                         id_evaluacion=lote.id_evaluacion) == 2
    for identificador in propios:
        actual = repo.buscar_por_id(db, identificador, bloquear=True)
        assert actual.estado == "CANCELADO" and actual.tipo_error is None
    assert repo.buscar_por_id(db, enviada.id_notificacion, bloquear=True).estado == "ENVIADO"
    assert repo.buscar_por_id(db, incierta.id_notificacion, bloquear=True).tipo_error == "INCIERTO"
    assert otra.estado == "PENDIENTE"


def test_dos_reservas_con_sesiones_independientes(db, datos, lote, motor_pruebas, exclusion_del_caso):
    exclusion_del_caso.liberar()
    fila = crear(db, datos, lote)
    identificador = fila.id_notificacion
    db.commit()
    barrera = Barrier(2)

    def intentar():
        from app.utils.exclusion_notificaciones import GuardiaNotificaciones
        from app.core.exceptions import AppError
        barrera.wait(timeout=5)
        try:
            with GuardiaNotificaciones():
                with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
                    resultado = repo.reservar(session, identificador, reserva_token=uuid4().hex,
                        fecha_intento=datos.fecha, reintentar_hasta=datos.fecha-timedelta(seconds=60), max_intentos=3)
                    session.commit()
                    return resultado
        except AppError as error:
            assert error.code=='EMISOR_OCUPADO'
            return 0

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(intentar) for _ in range(2)]
        assert sorted(futuro.result(timeout=8) for futuro in futuros) == [0, 1]
    actual = repo.buscar_por_id(db, identificador, bloquear=True)
    assert actual.estado == "PROCESANDO" and actual.intentos == 1


def test_tres_intentos_sin_reiniciar_contador_y_rollback(db, datos, lote):
    fila = crear(db, datos, lote)
    identificador = fila.id_notificacion
    for numero in range(3):
        fecha = datos.fecha + timedelta(seconds=numero*60)
        token = uuid4().hex
        assert repo.reservar(db, identificador, reserva_token=token, fecha_intento=fecha,
                            reintentar_hasta=fecha-timedelta(seconds=60), max_intentos=3) == 1
        assert repo.actualizar_reserva(db, identificador, reserva_token=token, vigente_desde=fecha-timedelta(seconds=120),
            estado="ERROR", fecha_envio=None, mensaje_error="Rechazo recuperable sintético", tipo_error="RECUPERABLE") == 1
    assert repo.reservar(db, identificador, reserva_token=uuid4().hex, fecha_intento=datos.fecha+timedelta(minutes=10),
                        reintentar_hasta=datos.fecha+timedelta(minutes=9), max_intentos=3) == 0
    assert repo.buscar_por_id(db, identificador, bloquear=True).intentos == 3
    db.rollback()
    assert db.scalar(select(NotificacionCorreo.id_notificacion).where(NotificacionCorreo.id_notificacion == identificador)) is None


@pytest.fixture(autouse=True)
def exclusion_del_caso():
    from app.utils.exclusion_notificaciones import GuardiaNotificaciones
    with GuardiaNotificaciones() as guardia:
        yield guardia
