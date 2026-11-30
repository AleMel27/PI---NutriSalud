from decimal import Decimal
from unittest.mock import call

from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.clasificacion_imc import ClasificacionIMC
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.repositories import evaluacion_imc_repository as repo
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from tests.unit.datos import CLASIFICACION_RESPUESTA, EVALUACION_RESPUESTA, IMC_INTERNO


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = EvaluacionIMC(id_evaluacion=7) if encontrado else None
    db.scalar.return_value = entidad
    assert repo.buscar_por_evaluacion(db, 7) is entidad
    consulta = db.scalar.call_args.args[0]
    assert consulta.whereclause.compare(EvaluacionIMC.id_evaluacion == 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = EvaluacionIMC()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, EvaluacionIMC())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


def test_consulta_carga_cabecera_y_clasificacion(db):
    repo.buscar_por_evaluacion(db, 7)
    sql = str(db.scalar.call_args.args[0].compile(dialect=mysql.dialect()))
    assert sql.count("LEFT OUTER JOIN") == 2
    assert "LEFT OUTER JOIN evaluacion AS" in sql
    assert "LEFT OUTER JOIN clasificacion_imc AS" in sql


def test_corregir_mediciones_y_resultados_aportados(db):
    detalle = EvaluacionIMC(id_evaluacion=7, id_clasificacion=1)
    clasificacion = ClasificacionIMC(id_clasificacion=2)
    valores = {"peso_kg": Decimal("80.00"), "talla_m": Decimal("1.75"),
               "imc": Decimal("26.12"), "clasificacion": clasificacion}
    assert repo.actualizar(db, detalle, **valores) is detalle
    assert detalle.id_evaluacion == 7
    assert detalle.peso_kg == valores["peso_kg"] and detalle.talla_m == valores["talla_m"]
    assert detalle.imc == valores["imc"] and detalle.id_clasificacion == 2
    assert detalle.clasificacion is clasificacion
    assert db.mock_calls == [call.flush()]


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, EvaluacionIMC(), peso_kg=Decimal("80"), talla_m=Decimal("1.75"),
                        imc=Decimal("26.12"), clasificacion=ClasificacionIMC(id_clasificacion=1))


def test_correccion_con_clasificacion_precargada_conserva_dto_coherente(db):
    anterior = ClasificacionIMC(**CLASIFICACION_RESPUESTA)
    nueva = ClasificacionIMC(**dict(CLASIFICACION_RESPUESTA, id_clasificacion=2,
                                   nombre="Ejemplo técnico nuevo", imc_minimo="25.00", imc_maximo="35.00"))
    detalle = EvaluacionIMC(**IMC_INTERNO, evaluacion=Evaluacion(**EVALUACION_RESPUESTA), clasificacion=anterior)
    assert detalle.clasificacion is anterior

    resultado = repo.actualizar(db, detalle, peso_kg=Decimal("80.00"), talla_m=Decimal("1.75"),
                                imc=Decimal("26.12"), clasificacion=nueva)

    assert resultado is detalle
    assert detalle.clasificacion is nueva
    respuesta = EvaluacionIMCResponse.model_validate(resultado)
    assert respuesta.id_clasificacion == respuesta.clasificacion.id_clasificacion == 2
    assert respuesta.clasificacion.nombre == nueva.nombre
    assert respuesta.evaluacion.id_evaluacion == detalle.id_evaluacion == 1
    assert anterior.id_clasificacion == 1
    assert db.mock_calls == [call.flush()]
