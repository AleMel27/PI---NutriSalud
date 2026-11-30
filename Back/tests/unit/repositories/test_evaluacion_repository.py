from datetime import datetime
from unittest.mock import call

from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.evaluacion import Evaluacion
from app.models.trabajador import Trabajador
from app.repositories import evaluacion_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = Evaluacion(id_evaluacion=7) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    db.get.assert_called_once_with(Evaluacion, 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = Evaluacion()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, Evaluacion())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("filtrar", [False, True])
def test_listado_historial_y_conteo(db, filtrar):
    desde, hasta = datetime(2026, 1, 1), datetime(2026, 2, 1)
    filtros = {}
    if filtrar:
        filtros = {"id_trabajador": 3, "id_tipo_evaluacion": 1, "id_empresa": 2, "desde": desde, "hasta": hasta}
    db.scalars.return_value.all.return_value = []
    db.scalar.return_value = 0
    assert repo.listar(db, offset=20, limit=10, **filtros) == []
    listado = db.scalars.call_args.args[0]
    if filtrar:
        assert listado.whereclause.compare(and_(Evaluacion.id_trabajador == 3, Evaluacion.id_tipo_evaluacion == 1,
            Trabajador.id_empresa == 2, Evaluacion.fecha_evaluacion >= desde, Evaluacion.fecha_evaluacion < hasta))
        enlace = listado.get_final_froms()[0]
        assert enlace.onclause.compare(Evaluacion.id_trabajador == Trabajador.id_trabajador)
    else:
        assert listado.whereclause is None
        assert listado.get_final_froms()[0] is Evaluacion.__table__
    assert [str(c) for c in listado._order_by_clauses] == ["evaluacion.fecha_evaluacion DESC", "evaluacion.id_evaluacion DESC"]
    assert listado._offset_clause.value == 20 and listado._limit_clause.value == 10
    assert repo.contar(db, **filtros) == 0
    conteo = db.scalar.call_args.args[0]
    if filtrar:
        assert conteo.whereclause.compare(listado.whereclause)
        assert conteo.get_final_froms()[0].onclause.compare(enlace.onclause)
    else:
        assert conteo.whereclause is None
    assert conteo._limit_clause is None and conteo._offset_clause is None
    assert str(conteo.selected_columns[0]) == "count(*)"


def test_historial_de_trabajador_sin_reemplazar_mediciones(db):
    entidades = [Evaluacion(id_evaluacion=2), Evaluacion(id_evaluacion=1)]
    db.scalars.return_value.all.return_value = entidades
    db.scalar.return_value = 2
    assert repo.listar(db, id_trabajador=7) is entidades
    assert db.scalars.call_args.args[0].whereclause.compare(Evaluacion.id_trabajador == 7)
    assert repo.contar(db, id_trabajador=7) == 2
    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_corregir_solo_fecha_y_observaciones(db):
    entidad = Evaluacion(id_evaluacion=7, id_trabajador=3, id_tipo_evaluacion=2, id_usuario_registro=4)
    fecha = datetime(2026, 1, 1, 10)
    assert repo.actualizar(db, entidad, fecha_evaluacion=fecha, observaciones=None) is entidad
    assert entidad.fecha_evaluacion == fecha and entidad.observaciones is None
    assert (entidad.id_evaluacion, entidad.id_trabajador, entidad.id_tipo_evaluacion, entidad.id_usuario_registro) == (7, 3, 2, 4)
    assert db.mock_calls == [call.flush()]


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, Evaluacion(), fecha_evaluacion=datetime(2026, 1, 1), observaciones=None)
