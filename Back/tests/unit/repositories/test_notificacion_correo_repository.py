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
