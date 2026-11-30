"""Contratos de tipo_evaluacion: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.tipo_evaluacion import (
    TipoEvaluacionBase,
    TipoEvaluacionCreateInterno,
    TipoEvaluacionResponse,
)
from tests.unit.datos import TIPO, TIPO_RESPUESTA

CONTRATOS = [
    (TipoEvaluacionBase, TIPO),
    (TipoEvaluacionCreateInterno, TIPO),
    (TipoEvaluacionResponse, TIPO_RESPUESTA),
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


@pytest.mark.parametrize("campo,maximo", [('nombre', 60), ('descripcion', 150)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(TIPO)
    datos[campo] = "a" * maximo
    assert TipoEvaluacionCreateInterno(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert TipoEvaluacionCreateInterno(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert TipoEvaluacionCreateInterno(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            TipoEvaluacionCreateInterno(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("codigo", ["IMC", "SALTO_VERTICAL"])
def test_codigos_oficiales(codigo):
    assert TipoEvaluacionCreateInterno(**dict(TIPO, codigo=codigo)).codigo.value == codigo


@pytest.mark.parametrize("codigo", ["OTRO", "imc", "123456", "", None])
def test_codigo_invalido(codigo):
    with pytest.raises(ValidationError) as error:
        TipoEvaluacionCreateInterno(**dict(TIPO, codigo=codigo))
    assert error.value.errors(include_input=False)[0]["loc"] == ("codigo",)


@pytest.mark.parametrize("identificador", [0, 256, True, "1", None])
def test_id_tipo_invalido(identificador):
    with pytest.raises(ValidationError) as error:
        TipoEvaluacionResponse(**dict(TIPO_RESPUESTA, id_tipo_evaluacion=identificador))
    assert error.value.errors(include_input=False)[0]["loc"] == ("id_tipo_evaluacion",)


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['descripcion']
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
