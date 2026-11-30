"""Contratos de clasificacion_imc: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.clasificacion_imc import (
    ClasificacionIMCBase,
    ClasificacionIMCCreateInterno,
    ClasificacionIMCUpdateInterno,
    ClasificacionIMCResponse,
)
from tests.unit.datos import CLASIFICACION, CLASIFICACION_RESPUESTA

CONTRATOS = [
    (ClasificacionIMCBase, CLASIFICACION),
    (ClasificacionIMCCreateInterno, CLASIFICACION),
    (ClasificacionIMCUpdateInterno, {}),
    (ClasificacionIMCResponse, CLASIFICACION_RESPUESTA),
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


@pytest.mark.parametrize("campo,maximo", [('nombre', 40)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(CLASIFICACION)
    datos[campo] = "a" * maximo
    assert ClasificacionIMCCreateInterno(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert ClasificacionIMCCreateInterno(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert ClasificacionIMCCreateInterno(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            ClasificacionIMCCreateInterno(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


def test_actualizacion_vacia_y_omision():
    objeto = ClasificacionIMCUpdateInterno()
    assert objeto.model_fields_set == set()
    assert objeto.model_dump(exclude_unset=True) == {}


@pytest.mark.parametrize("campo", ['nombre', 'imc_minimo', 'imc_maximo', 'orden'])
def test_actualizacion_null_rechazado(campo):
    with pytest.raises(ValidationError) as error:
        ClasificacionIMCUpdateInterno(**{campo: None})
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == ()
    assert campo in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("minimo,maximo", [("18.50", "25.00"), ("-10.00", "-1.00")])
def test_rangos_validos_sin_reglas_medicas_nuevas(minimo, maximo):
    objeto = ClasificacionIMCCreateInterno(**dict(CLASIFICACION, imc_minimo=minimo, imc_maximo=maximo))
    assert objeto.imc_minimo < objeto.imc_maximo
    assert objeto.orden == 0


@pytest.mark.parametrize("minimo,maximo", [("25.00", "25.00"), ("30.00", "18.50")])
def test_rango_invalido(minimo, maximo):
    with pytest.raises(ValidationError) as error:
        ClasificacionIMCCreateInterno(**dict(CLASIFICACION, imc_minimo=minimo, imc_maximo=maximo))
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and "imc_minimo" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("campo", ["imc_minimo", "imc_maximo"])
@pytest.mark.parametrize("valor", ["1.001", "18.500", "1000.00", "NaN", "Infinity", True, None])
def test_decimal_clasificacion_invalido(campo, valor):
    with pytest.raises(ValidationError) as error:
        ClasificacionIMCCreateInterno(**dict(CLASIFICACION, **{campo: valor}))
    assert error.value.errors(include_input=False)[0]["loc"] == (campo,)


@pytest.mark.parametrize("orden", [0, 255])
def test_orden_valido(orden):
    assert ClasificacionIMCCreateInterno(**dict(CLASIFICACION, orden=orden)).orden == orden


@pytest.mark.parametrize("orden", [-1, 256, True, "1", None])
def test_orden_invalido(orden):
    with pytest.raises(ValidationError) as error:
        ClasificacionIMCCreateInterno(**dict(CLASIFICACION, orden=orden))
    assert error.value.errors(include_input=False)[0]["loc"] == ("orden",)


def test_limites_parciales_no_inventan_el_otro_valor():
    assert ClasificacionIMCUpdateInterno(imc_minimo="30.00").model_fields_set == {"imc_minimo"}
    assert ClasificacionIMCUpdateInterno(imc_maximo="10.00").model_fields_set == {"imc_maximo"}
    with pytest.raises(ValidationError) as error:
        ClasificacionIMCUpdateInterno(imc_minimo="30.00", imc_maximo="10.00")
    assert error.value.errors(include_input=False)[0]["loc"] == ()


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = []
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
