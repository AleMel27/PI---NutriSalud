from decimal import Decimal
from unittest.mock import call

from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.repositories import evaluacion_salto_vertical_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = EvaluacionSaltoVertical(id_evaluacion=7) if encontrado else None
    db.scalar.return_value = entidad
    assert repo.buscar_por_evaluacion(db, 7) is entidad
    consulta = db.scalar.call_args.args[0]
    assert consulta.whereclause.compare(EvaluacionSaltoVertical.id_evaluacion == 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = EvaluacionSaltoVertical()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, EvaluacionSaltoVertical())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


def test_consulta_carga_cabecera_sin_otros_historiales(db):
    repo.buscar_por_evaluacion(db, 7)
    sql = str(db.scalar.call_args.args[0].compile(dialect=mysql.dialect()))
    assert sql.count("LEFT OUTER JOIN") == 1
    assert "LEFT OUTER JOIN evaluacion AS" in sql


def test_corregir_sin_cambiar_autorizacion_historica(db):
    detalle = EvaluacionSaltoVertical(id_evaluacion=7, id_autorizacion=3)
    valores = {"peso_kg": Decimal("80.00"), "alcance_pie_cm": Decimal("200.0"),
               "alcance_salto_cm": Decimal("240.0"), "altura_salto_cm": Decimal("40.0"),
               "potencia_pico_w": Decimal("3997.00")}
    assert repo.actualizar(db, detalle, **valores) is detalle
    assert detalle.id_evaluacion == 7 and detalle.id_autorizacion == 3
    assert detalle.peso_kg == valores["peso_kg"]
    assert detalle.alcance_pie_cm == valores["alcance_pie_cm"]
    assert detalle.alcance_salto_cm == valores["alcance_salto_cm"]
    assert detalle.altura_salto_cm == valores["altura_salto_cm"]
    assert detalle.potencia_pico_w == valores["potencia_pico_w"]
    assert db.mock_calls == [call.flush()]


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, EvaluacionSaltoVertical(), peso_kg=Decimal("80"), alcance_pie_cm=Decimal("200"),
                        alcance_salto_cm=Decimal("240"), altura_salto_cm=Decimal("40"), potencia_pico_w=Decimal("3997"))
