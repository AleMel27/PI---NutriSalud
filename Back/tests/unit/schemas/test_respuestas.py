import json

import pytest
from pydantic import ValidationError

from app.schemas.paginacion import RespuestaPaginada
from app.schemas.respuestas import RespuestaError, RespuestaExitosa
from app.schemas.usuario import UsuarioResponse
from app.utils.respuestas import respuesta_error, respuesta_exitosa
from tests.unit.datos import USUARIO_RESPUESTA


@pytest.mark.parametrize("tipo,data", [(dict, {"id": 1}), (list[int], [1, 2]), (list[int], []), (type(None), None)])
def test_exito_compatible_con_helper(tipo, data):
    esperado = respuesta_exitosa("Operación realizada correctamente", data)
    dto = RespuestaExitosa[tipo](**esperado)
    assert dto.model_dump() == esperado
    assert set(dto.model_dump()) == {"success", "message", "data"}


def test_error_compatible_con_helper():
    esperado = respuesta_error("La empresa no fue encontrada", "EMPRESA_NO_ENCONTRADA")
    dto = RespuestaError(**esperado)
    assert dto.model_dump() == esperado
    assert set(dto.model_dump()) == {"success", "message", "code"}


def test_pagina_tipificada_con_dto_publico_sin_acceso_al_hash():
    class UsuarioPublico:
        @property
        def password_hash(self):
            raise AssertionError("No se debe leer el hash")

    origen = UsuarioPublico()
    for nombre, valor in USUARIO_RESPUESTA.items():
        setattr(origen, nombre, valor)
    usuario = UsuarioResponse.model_validate(origen)
    pagina = RespuestaPaginada[UsuarioResponse](items=[usuario], page=1, size=10, total=1, total_pages=1)
    dto = RespuestaExitosa[RespuestaPaginada[UsuarioResponse]](**respuesta_exitosa("Usuarios obtenidos correctamente", pagina))
    salida = json.loads(dto.model_dump_json())
    assert salida["data"]["items"][0]["id_usuario"] == 1
    assert "password_hash" not in dto.model_dump_json()
    assert isinstance(dto.data.items[0], UsuarioResponse)


@pytest.mark.parametrize("contrato,datos", [
    (RespuestaExitosa[int], dict(success=True, message="Correcto", data=1)),
    (RespuestaError, dict(success=False, message="Error", code="ERROR_INTERNO")),
])
def test_obligatorios_extras_y_json_schema(contrato, datos):
    for campo in datos:
        incompletos = dict(datos)
        incompletos.pop(campo)
        with pytest.raises(ValidationError):
            contrato(**incompletos)
    with pytest.raises(ValidationError):
        contrato(**dict(datos, status_code=200))
    assert contrato.model_json_schema()["type"] == "object"
    assert contrato.model_json_schema(mode="serialization")["type"] == "object"


@pytest.mark.parametrize("contrato,datos", [
    (RespuestaExitosa[int], dict(success=False, message="Correcto", data=1)),
    (RespuestaError, dict(success=True, message="Error", code="ERROR_INTERNO")),
])
def test_success_incorrecto(contrato, datos):
    with pytest.raises(ValidationError):
        contrato(**datos)
