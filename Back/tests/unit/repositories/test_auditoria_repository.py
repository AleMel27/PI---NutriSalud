from datetime import datetime
from unittest.mock import call

from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.auditoria import Auditoria
from app.repositories import auditoria_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = Auditoria(id_auditoria=7) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    db.get.assert_called_once_with(Auditoria, 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = Auditoria()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, Auditoria())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("filtrar", [False, True])
def test_historial_y_conteo(db, filtrar):
    desde, hasta = datetime(2026, 1, 1), datetime(2026, 2, 1)
    filtros = {}
    if filtrar:
        filtros = {"id_usuario": 3, "accion": "CORREGIR", "entidad": "evaluacion", "id_entidad": 7,
                   "desde": desde, "hasta": hasta}
    db.scalars.return_value.all.return_value = []
    db.scalar.return_value = 0
    assert repo.listar(db, offset=30, limit=10, **filtros) == []
    listado = db.scalars.call_args.args[0]
    if filtrar:
        assert listado.whereclause.compare(and_(Auditoria.id_usuario == 3, Auditoria.accion == "CORREGIR",
            Auditoria.entidad == "evaluacion", Auditoria.id_entidad == 7,
            Auditoria.fecha >= desde, Auditoria.fecha < hasta))
    else:
        assert listado.whereclause is None
    assert [str(c) for c in listado._order_by_clauses] == ["auditoria.fecha DESC", "auditoria.id_auditoria DESC"]
    assert listado._offset_clause.value == 30 and listado._limit_clause.value == 10
    assert repo.contar(db, **filtros) == 0
    conteo = db.scalar.call_args.args[0]
    if filtrar:
        assert conteo.whereclause.compare(listado.whereclause)
    else:
        assert conteo.whereclause is None
    assert conteo._limit_clause is None and conteo._offset_clause is None
    assert str(conteo.selected_columns[0]) == "count(*)"


def test_historial_con_registros(db):
    entidad = Auditoria(id_auditoria=2, detalle={"campo": "valor ficticio"})
    db.scalars.return_value.all.return_value = [entidad]
    db.scalar.return_value = 1
    assert repo.listar(db) == [entidad]
    assert repo.contar(db) == 1
    assert entidad.detalle == {"campo": "valor ficticio"}
