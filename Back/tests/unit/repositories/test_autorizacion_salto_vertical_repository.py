from datetime import datetime
from unittest.mock import call

from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.repositories import autorizacion_salto_vertical_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = AutorizacionSaltoVertical(id_autorizacion=7) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    db.get.assert_called_once_with(AutorizacionSaltoVertical, 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = AutorizacionSaltoVertical()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, AutorizacionSaltoVertical())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("hasta", [None, datetime(2026, 1, 10, 12)])
@pytest.mark.parametrize("estado", [None, "AUTORIZADO", "NO_AUTORIZADO"])
def test_ultima_decision_incluye_restricciones_y_fecha_inclusiva(db, hasta, estado):
    entidad = AutorizacionSaltoVertical(estado=estado) if estado else None
    db.scalar.return_value = entidad
    assert repo.obtener_ultima(db, 7, hasta=hasta) is entidad
    consulta = db.scalar.call_args.args[0]
    condiciones = [AutorizacionSaltoVertical.id_trabajador == 7]
    if hasta is not None:
        condiciones.append(AutorizacionSaltoVertical.fecha_decision <= hasta)
    assert consulta.whereclause.compare(and_(*condiciones))
    assert [str(c) for c in consulta._order_by_clauses] == [
        "autorizacion_salto_vertical.fecha_decision DESC", "autorizacion_salto_vertical.id_autorizacion DESC"]
    assert consulta._limit_clause.value == 1
    db.flush.assert_not_called()


@pytest.mark.parametrize("vacio", [False, True])
def test_historial_paginado(db, vacio):
    entidades = [] if vacio else [AutorizacionSaltoVertical(id_autorizacion=3)]
    db.scalars.return_value.all.return_value = entidades
    assert repo.listar_historial(db, 7, offset=10, limit=5) is entidades
    consulta = db.scalars.call_args.args[0]
    assert consulta.whereclause.compare(AutorizacionSaltoVertical.id_trabajador == 7)
    assert [str(c) for c in consulta._order_by_clauses] == [
        "autorizacion_salto_vertical.fecha_decision DESC", "autorizacion_salto_vertical.id_autorizacion DESC"]
    assert consulta._offset_clause.value == 10 and consulta._limit_clause.value == 5
