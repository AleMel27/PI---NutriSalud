"""Contratos de evaluacion: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.evaluacion import (
    EvaluacionBase,
    EvaluacionCreateInterna,
    EvaluacionResponse,
)
from tests.unit.datos import EVALUACION, EVALUACION_INTERNA, EVALUACION_RESPUESTA

CONTRATOS = [
    (EvaluacionBase, EVALUACION),
    (EvaluacionCreateInterna, EVALUACION_INTERNA),
    (EvaluacionResponse, EVALUACION_RESPUESTA),
]


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_construccion_serializacion_y_json_schema(contrato, datos):
    objeto = contrato(**datos)

    salida = json.loads(objeto.model_dump_json())
    assert set(salida) == set(contrato.model_fields)
    assert contrato.model_json_schema()["type"] == "object"
    assert contrato.model_json_schema(mode="serialization")["type"] == "object"
    assert "password_hash" not in salida
    assert "codigo_hash" not in salida or contrato.__name__ == "VerificacionCorreoCreateInterno"


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_campos_obligatorios(contrato, datos):
    # Partir siempre de datos válidos evita fallos por campos ajenos al caso.
    contrato(**datos)
    for campo, definicion in contrato.model_fields.items():
        if definicion.is_required():
            incompletos = dict(datos)
            incompletos.pop(campo)
            with pytest.raises(ValidationError) as error:
                contrato(**incompletos)
            assert any(e["loc"] == (campo,) and e["type"] == "missing"
                       for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_campos_desconocidos(contrato, datos):
    entrada = dict(datos, campo_desconocido="dato")
    if contrato.model_config.get("extra") == "forbid":
        with pytest.raises(ValidationError) as error:
            contrato(**entrada)
        assert any(e["loc"] == ("campo_desconocido",) and e["type"] == "extra_forbidden"
                   for e in error.value.errors(include_input=False))
    else:
        respuesta = contrato(**entrada)
        assert "campo_desconocido" not in respuesta.model_dump()


@pytest.mark.parametrize("campo,maximo", [('observaciones', 255)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(EVALUACION)
    datos[campo] = "a" * maximo
    assert EvaluacionBase(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert EvaluacionBase(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert EvaluacionBase(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            EvaluacionBase(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("campo,valor", [("id_trabajador", 0), ("id_trabajador", True),
    ("id_trabajador", "1"), ("fecha_evaluacion", None), ("observaciones", "a" * 256)])
def test_evaluacion_campos_invalidos(campo, valor):
    with pytest.raises(ValidationError) as error:
        EvaluacionBase(**dict(EVALUACION, **{campo: valor}))
    assert error.value.errors(include_input=False)[0]["loc"] == (campo,)


@pytest.mark.parametrize("campo", ["id_evaluacion", "id_tipo_evaluacion", "id_usuario_registro", "fecha_registro"])
def test_evaluacion_publica_rechaza_internos(campo):
    with pytest.raises(ValidationError) as error:
        EvaluacionBase(**dict(EVALUACION, **{campo: 1}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


def test_fecha_futura_sigue_admitida():
    from datetime import timedelta
    from app.schemas._common import ahora_peru
    futuro = ahora_peru().replace(tzinfo=None, microsecond=0) + timedelta(days=1)
    assert EvaluacionBase(**dict(EVALUACION, fecha_evaluacion=futuro)).fecha_evaluacion == futuro


def test_observaciones_null_y_omision():
    datos = dict(EVALUACION)
    datos.pop("observaciones")
    assert EvaluacionBase(**datos).observaciones is None
    assert EvaluacionBase(**dict(datos, observaciones=None)).observaciones is None


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['observaciones']
    for campo in contrato.model_fields:
        entrada = dict(datos, **{campo: None})
        if campo in campos_anulables:
            assert contrato(**entrada).model_dump()[campo] is None
        else:
            with pytest.raises(ValidationError) as error:
                contrato(**entrada)
            detalle = error.value.errors(include_input=False)[0]
            if detalle["loc"] == ():
                # Parcial rechaza NULL antes de validar el campo individual.
                assert campo in str(detalle["ctx"]["error"])
            else:
                assert detalle["loc"] == (campo,)
