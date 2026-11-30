"""Contratos de evaluacion_salto_vertical: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.evaluacion_salto_vertical import (
    EvaluacionSaltoVerticalBase,
    EvaluacionSaltoVerticalCreate,
    EvaluacionSaltoVerticalUpdate,
    EvaluacionSaltoVerticalCreateInterno,
    EvaluacionSaltoVerticalResponse,
)
from tests.unit.datos import SALTO, EVALUACION, SALTO_INTERNO, SALTO_RESPUESTA

CONTRATOS = [
    (EvaluacionSaltoVerticalBase, SALTO),
    (EvaluacionSaltoVerticalCreate, dict(SALTO, **EVALUACION)),
    (EvaluacionSaltoVerticalUpdate, dict(alcance_salto_cm="260.0", motivo_correccion="Error de transcripción")),
    (EvaluacionSaltoVerticalCreateInterno, SALTO_INTERNO),
    (EvaluacionSaltoVerticalResponse, SALTO_RESPUESTA),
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


@pytest.mark.parametrize("pie,salto", [("100.0", "100.1"), ("200.0", "240.0"),
    ("200.0", "200.1"), ("200.0", "350.0"), ("350.0", "500.0")])
def test_mediciones_validas(pie, salto):
    objeto = EvaluacionSaltoVerticalBase(**dict(SALTO, alcance_pie_cm=pie, alcance_salto_cm=salto))
    assert objeto.alcance_salto_cm > objeto.alcance_pie_cm


@pytest.mark.parametrize("pie,salto,campo", [("99.9", "140.0", "alcance_pie_cm"),
    ("350.1", "400.0", "alcance_pie_cm"), ("350.0", "500.1", "alcance_salto_cm"),
    ("100.0", "99.9", "alcance_salto_cm")])
def test_limites_individuales_invalidos(pie, salto, campo):
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalBase(**dict(SALTO, alcance_pie_cm=pie, alcance_salto_cm=salto))
    assert error.value.errors(include_input=False)[0]["loc"] == (campo,)


@pytest.mark.parametrize("pie,salto", [("200.0", "200.0"), ("200.0", "199.9"),
    ("200.0", "350.1"), ("100.0", "100.0")])
def test_diferencia_salto_invalida(pie, salto):
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalBase(**dict(SALTO, alcance_pie_cm=pie, alcance_salto_cm=salto))
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and "alcance de pie" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("campo", ["peso_kg", "alcance_pie_cm", "alcance_salto_cm"])
@pytest.mark.parametrize("valor", ["200.01", "200.00", "NaN", "Infinity", True, False, None])
def test_mediciones_invalidas(campo, valor):
    # Peso permite escala 2; utilizar escala 3 para aislar ese error.
    if campo == "peso_kg" and valor in ["200.01", "200.00"]:
        valor += "0"
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalBase(**dict(SALTO, **{campo: valor}))
    assert error.value.errors(include_input=False)[0]["loc"] == (campo,)


@pytest.mark.parametrize("altura", ["0.1", "50.0", "150.0"])
def test_altura_interna_valida(altura):
    from decimal import Decimal
    assert EvaluacionSaltoVerticalCreateInterno(**dict(SALTO_INTERNO, altura_salto_cm=altura)).altura_salto_cm == Decimal(altura)


@pytest.mark.parametrize("altura", ["0.0", "-0.1", "150.1", "50.01", "50.00", "NaN", "Infinity", True, None])
def test_altura_interna_invalida(altura):
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalCreateInterno(**dict(SALTO_INTERNO, altura_salto_cm=altura))
    assert error.value.errors(include_input=False)[0]["loc"] == ("altura_salto_cm",)


@pytest.mark.parametrize("potencia", ["-999999.99", "-1.00", "0.00", "999999.99"])
def test_potencia_capacidad_y_signo(potencia):
    from decimal import Decimal
    assert EvaluacionSaltoVerticalCreateInterno(**dict(SALTO_INTERNO, potencia_pico_w=potencia)).potencia_pico_w == Decimal(potencia)


@pytest.mark.parametrize("potencia", ["-1000000.00", "1000000.00", "1.001", "1.000", "NaN", "Infinity", True, None])
def test_potencia_invalida(potencia):
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalCreateInterno(**dict(SALTO_INTERNO, potencia_pico_w=potencia))
    assert error.value.errors(include_input=False)[0]["loc"] == ("potencia_pico_w",)


@pytest.mark.parametrize("campo", ["id_autorizacion", "altura_salto_cm", "potencia_pico_w", "id_usuario_registro", "id_tipo_evaluacion", "id_evaluacion"])
def test_creacion_publica_rechaza_internos(campo):
    from tests.unit.datos import EVALUACION
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalCreate(**dict(SALTO, **EVALUACION, **{campo: 1}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


def test_autorizacion_interna_obligatoria():
    datos = dict(SALTO_INTERNO)
    datos.pop("id_autorizacion")
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalCreateInterno(**datos)
    assert error.value.errors(include_input=False)[0]["loc"] == ("id_autorizacion",)


@pytest.mark.parametrize("campo,valor", [("alcance_pie_cm", "350.0"), ("alcance_salto_cm", "100.0")])
def test_un_alcance_parcial_requiere_servicio(campo, valor):
    objeto = EvaluacionSaltoVerticalUpdate(**{campo: valor}, motivo_correccion="Error de transcripción")
    assert objeto.model_fields_set == {campo, "motivo_correccion"}
    assert set(objeto.model_dump(exclude_unset=True)) == {campo, "motivo_correccion"}


@pytest.mark.parametrize("motivo", ["Error de transcripción", "a" * 500])
def test_correccion_valida(motivo):
    objeto = EvaluacionSaltoVerticalUpdate(peso_kg="82.00", motivo_correccion=motivo)
    assert objeto.motivo_correccion == motivo
    assert objeto.model_fields_set == {"peso_kg", "motivo_correccion"}
    assert set(objeto.model_dump(exclude_unset=True)) == {"peso_kg", "motivo_correccion"}


@pytest.mark.parametrize("motivo", ["", " ", "\t", "\n", "a" * 501])
def test_motivo_invalido(motivo):
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalUpdate(peso_kg="82.00", motivo_correccion=motivo)
    assert error.value.errors(include_input=False)[0]["loc"] == ("motivo_correccion",)


def test_motivo_null_rechazado_por_regla_de_parciales():
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalUpdate(peso_kg="82.00", motivo_correccion=None)
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == ()
    assert "motivo_correccion" in str(detalle["ctx"]["error"])


def test_motivo_ausente():
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalUpdate(peso_kg="82.00")
    assert error.value.errors(include_input=False)[0]["loc"] == ("motivo_correccion",)


def test_motivo_sin_cambios_rechazado():
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalUpdate(motivo_correccion="Error de transcripción")
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and "campo" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("campo", ["id_trabajador", "id_tipo_evaluacion", "id_usuario_registro", "id_autorizacion", "imc", "id_clasificacion", "altura_salto_cm", "potencia_pico_w"])
def test_correccion_rechaza_identidades_y_calculados(campo):
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalUpdate(peso_kg="82.00", motivo_correccion="Error", **{campo: 1})
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("campo", ['peso_kg', 'alcance_pie_cm', 'alcance_salto_cm', 'fecha_evaluacion'])
def test_correccion_null_no_anulable(campo):
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalUpdate(motivo_correccion="Error", **{campo: None})
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and campo in str(detalle["ctx"]["error"])


def test_correccion_null_en_observaciones():
    objeto = EvaluacionSaltoVerticalUpdate(motivo_correccion="Eliminar observación errónea", observaciones=None)
    assert objeto.model_dump(exclude_unset=True) == {"motivo_correccion": "Eliminar observación errónea", "observaciones": None}


def test_correccion_vacia_rechazada():
    with pytest.raises(ValidationError) as error:
        EvaluacionSaltoVerticalUpdate()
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
