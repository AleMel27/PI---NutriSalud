"""Contratos de evaluacion_imc: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.evaluacion_imc import (
    EvaluacionIMCBase,
    EvaluacionIMCCreate,
    EvaluacionIMCUpdate,
    EvaluacionIMCCreateInterno,
    EvaluacionIMCResponse,
)
from tests.unit.datos import IMC, EVALUACION, IMC_INTERNO, IMC_RESPUESTA

CONTRATOS = [
    (EvaluacionIMCBase, IMC),
    (EvaluacionIMCCreate, dict(IMC, **EVALUACION)),
    (EvaluacionIMCUpdate, dict(peso_kg="82.00", motivo_correccion="Error de transcripción")),
    (EvaluacionIMCCreateInterno, IMC_INTERNO),
    (EvaluacionIMCResponse, IMC_RESPUESTA),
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


@pytest.mark.parametrize("peso", ["20.00", "70.50", "300.00"])
def test_peso_valido(peso):
    from decimal import Decimal
    assert EvaluacionIMCCreate(**dict(IMC, **EVALUACION, peso_kg=peso)).peso_kg == Decimal(peso)


@pytest.mark.parametrize("peso", ["-1", "0", "19.99", "300.01", "500", "70.501", "70.500", "NaN", "Infinity", True, False, None])
def test_peso_invalido(peso):
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCCreate(**dict(IMC, **EVALUACION, peso_kg=peso))
    assert error.value.errors(include_input=False)[0]["loc"] == ("peso_kg",)


@pytest.mark.parametrize("talla", ["1.00", "1.72", "2.50"])
def test_talla_valida(talla):
    from decimal import Decimal
    assert EvaluacionIMCCreate(**dict(IMC, **EVALUACION, talla_m=talla)).talla_m == Decimal(talla)


@pytest.mark.parametrize("talla", ["0", "0.99", "2.51", "1.721", "1.720", "NaN", "Infinity", True, False, None])
def test_talla_invalida(talla):
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCCreate(**dict(IMC, **EVALUACION, talla_m=talla))
    assert error.value.errors(include_input=False)[0]["loc"] == ("talla_m",)


@pytest.mark.parametrize("campo", ["imc", "id_clasificacion", "id_usuario_registro", "id_tipo_evaluacion", "id_evaluacion"])
def test_creacion_publica_rechaza_calculados(campo):
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCCreate(**dict(IMC, **EVALUACION, **{campo: 1}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


def test_imc_interno_conserva_signo_hasta_aprobacion():
    assert EvaluacionIMCCreateInterno(**dict(IMC_INTERNO, imc="-1.00")).imc < 0


@pytest.mark.parametrize("motivo", ["Error de transcripción", "a" * 500])
def test_correccion_valida(motivo):
    objeto = EvaluacionIMCUpdate(peso_kg="82.00", motivo_correccion=motivo)
    assert objeto.motivo_correccion == motivo
    assert objeto.model_fields_set == {"peso_kg", "motivo_correccion"}
    assert set(objeto.model_dump(exclude_unset=True)) == {"peso_kg", "motivo_correccion"}


@pytest.mark.parametrize("motivo", ["", " ", "\t", "\n", "a" * 501])
def test_motivo_invalido(motivo):
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCUpdate(peso_kg="82.00", motivo_correccion=motivo)
    assert error.value.errors(include_input=False)[0]["loc"] == ("motivo_correccion",)


def test_motivo_null_rechazado_por_regla_de_parciales():
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCUpdate(peso_kg="82.00", motivo_correccion=None)
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == ()
    assert "motivo_correccion" in str(detalle["ctx"]["error"])


def test_motivo_ausente():
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCUpdate(peso_kg="82.00")
    assert error.value.errors(include_input=False)[0]["loc"] == ("motivo_correccion",)


def test_motivo_sin_cambios_rechazado():
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCUpdate(motivo_correccion="Error de transcripción")
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and "campo" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("campo", ["id_trabajador", "id_tipo_evaluacion", "id_usuario_registro", "id_autorizacion", "imc", "id_clasificacion", "altura_salto_cm", "potencia_pico_w"])
def test_correccion_rechaza_identidades_y_calculados(campo):
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCUpdate(peso_kg="82.00", motivo_correccion="Error", **{campo: 1})
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("campo", ['peso_kg', 'talla_m', 'fecha_evaluacion'])
def test_correccion_null_no_anulable(campo):
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCUpdate(motivo_correccion="Error", **{campo: None})
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and campo in str(detalle["ctx"]["error"])


def test_correccion_null_en_observaciones():
    objeto = EvaluacionIMCUpdate(motivo_correccion="Eliminar observación errónea", observaciones=None)
    assert objeto.model_dump(exclude_unset=True) == {"motivo_correccion": "Eliminar observación errónea", "observaciones": None}


def test_correccion_vacia_rechazada():
    with pytest.raises(ValidationError) as error:
        EvaluacionIMCUpdate()
    assert error.value.errors(include_input=False)[0]["loc"] == ("motivo_correccion",)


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
