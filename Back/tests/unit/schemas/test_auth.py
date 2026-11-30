"""Contratos de auth: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.auth import (
    LoginRequest,
    TokenResponse,
    AuthResponse,
    CambioPasswordRequest,
)
from tests.unit.datos import LOGIN, TOKEN, AUTH, CAMBIO_PASSWORD

CONTRATOS = [
    (LoginRequest, LOGIN),
    (TokenResponse, TOKEN),
    (AuthResponse, AUTH),
    (CambioPasswordRequest, CAMBIO_PASSWORD),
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


@pytest.mark.parametrize("contrato,campo,datos", [
    (LoginRequest, "password", LOGIN), (CambioPasswordRequest, "password_actual", CAMBIO_PASSWORD),
    (CambioPasswordRequest, "password_nuevo", CAMBIO_PASSWORD),
])
def test_password_en_autenticacion(contrato, campo, datos):
    for valor in ["", "abcde", "      ", "\t" * 6, "\n" * 6, "a" * 73]:
        with pytest.raises(ValidationError) as error:
            contrato(**dict(datos, **{campo: valor}))
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))
    objeto = contrato(**dict(datos, **{campo: "  ab  "}))
    assert getattr(objeto, campo).get_secret_value() == "  ab  "
    assert "  ab  " not in repr(objeto) and "  ab  " not in objeto.model_dump_json()


@pytest.mark.parametrize("token", ["", " ", "\t\n", None])
def test_token_vacio_rechazado(token):
    with pytest.raises(ValidationError) as error:
        TokenResponse(access_token=token)
    assert error.value.errors(include_input=False)[0]["loc"] == ("access_token",)


def test_token_serializa_pero_no_aparece_en_repr():
    objeto = TokenResponse(access_token="token-sintetico")
    assert objeto.token_type == "bearer"
    assert objeto.model_dump()["access_token"] == "token-sintetico"
    assert "token-sintetico" not in repr(objeto)


@pytest.mark.parametrize("tipo", ["Bearer", "otro", " bearer ", None])
def test_token_type_solo_bearer(tipo):
    with pytest.raises(ValidationError) as error:
        TokenResponse(access_token="token-sintetico", token_type=tipo)
    assert error.value.errors(include_input=False)[0]["loc"] == ("token_type",)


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
