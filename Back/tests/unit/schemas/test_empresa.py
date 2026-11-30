"""Contratos de empresa: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.empresa import (
    EmpresaBase,
    EmpresaCreate,
    EmpresaUpdate,
    EmpresaResponse,
)
from tests.unit.datos import EMPRESA, EMPRESA_RESPUESTA

CONTRATOS = [
    (EmpresaBase, EMPRESA),
    (EmpresaCreate, EMPRESA),
    (EmpresaUpdate, {}),
    (EmpresaResponse, EMPRESA_RESPUESTA),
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


@pytest.mark.parametrize("campo,maximo", [('razon_social', 150), ('nombre_contacto', 100), ('telefono', 20), ('direccion', 200)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(EMPRESA)
    datos[campo] = "a" * maximo
    assert EmpresaCreate(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert EmpresaCreate(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert EmpresaCreate(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            EmpresaCreate(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


def test_actualizacion_vacia_y_omision():
    objeto = EmpresaUpdate()
    assert objeto.model_fields_set == set()
    assert objeto.model_dump(exclude_unset=True) == {}


@pytest.mark.parametrize("campo", ['nombre_contacto', 'correo_contacto', 'telefono', 'direccion'])
def test_actualizacion_null_permitido(campo):
    objeto = EmpresaUpdate(**{campo: None})
    assert objeto.model_fields_set == {campo}
    assert objeto.model_dump(exclude_unset=True) == {campo: None}


@pytest.mark.parametrize("campo", ['ruc', 'razon_social', 'activo'])
def test_actualizacion_null_rechazado(campo):
    with pytest.raises(ValidationError) as error:
        EmpresaUpdate(**{campo: None})
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == ()
    assert campo in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("activo", [True, False])
def test_activo_publico_estricto_valido(activo):
    assert EmpresaCreate(**dict(EMPRESA, activo=activo)).activo is activo
    assert EmpresaUpdate(activo=activo).model_dump(exclude_unset=True) == {"activo": activo}


@pytest.mark.parametrize("activo", [0, 1, "true", "false", None])
def test_activo_publico_invalido(activo):
    with pytest.raises(ValidationError) as error:
        EmpresaCreate(**dict(EMPRESA, activo=activo))
    assert any(e["loc"] == ("activo",) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("activo", [0, 1])
def test_activo_respuesta_acepta_tinyint_orm(activo):
    from types import SimpleNamespace
    entidad = SimpleNamespace(**dict(EMPRESA_RESPUESTA, activo=activo))
    assert EmpresaResponse.model_validate(entidad).activo is bool(activo)


@pytest.mark.parametrize("ruc", ["1234567890", "123456789012", "1234567890A", "1234567890-", "１２３４５６７８９０１", "١٢٣٤٥٦٧٨٩٠١", None])
def test_ruc_invalido(ruc):
    with pytest.raises(ValidationError) as error:
        EmpresaCreate(**dict(EMPRESA, ruc=ruc))
    assert error.value.errors(include_input=False)[0]["loc"] == ("ruc",)


def test_ruc_con_ceros_y_espacios_exteriores():
    assert EmpresaCreate(**dict(EMPRESA, ruc="  01234567890  ")).ruc == "01234567890"


@pytest.mark.parametrize("campo", ["nombre_contacto", "correo_contacto", "telefono", "direccion"])
def test_opcionales_null(campo):
    assert EmpresaCreate(**dict(EMPRESA, **{campo: None})).model_dump()[campo] is None


def test_telefono_no_inventa_regex():
    assert EmpresaCreate(**dict(EMPRESA, telefono="+51 (01) 123-4567")).telefono == "+51 (01) 123-4567"


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['nombre_contacto', 'correo_contacto', 'telefono', 'direccion']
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
