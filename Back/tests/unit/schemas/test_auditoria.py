"""Contratos de auditoria: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.auditoria import (
    AuditoriaBase,
    AuditoriaCreateInterna,
    AuditoriaResponse,
)
from tests.unit.datos import AUDITORIA, AUDITORIA_RESPUESTA

CONTRATOS = [
    (AuditoriaBase, AUDITORIA),
    (AuditoriaCreateInterna, AUDITORIA),
    (AuditoriaResponse, AUDITORIA_RESPUESTA),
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


@pytest.mark.parametrize("campo,maximo", [('accion', 30), ('entidad', 50)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(AUDITORIA)
    datos[campo] = "a" * maximo
    assert AuditoriaCreateInterna(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert AuditoriaCreateInterna(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert AuditoriaCreateInterna(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            AuditoriaCreateInterna(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("ip,esperado", [("127.0.0.1", "127.0.0.1"), (" 192.168.1.1 ", "192.168.1.1"),
    ("2001:0db8:0000:0000:0000:0000:0000:0001", "2001:db8::1"), ("::1", "::1"), (None, None)])
def test_ip_valida_y_canonica(ip, esperado):
    assert AuditoriaCreateInterna(**dict(AUDITORIA, direccion_ip=ip)).direccion_ip == esperado


@pytest.mark.parametrize("ip", ["", " ", "999.1.1.1", "dirección", "fe80::1%eth0", 123, True])
def test_ip_invalida(ip):
    with pytest.raises(ValidationError) as error:
        AuditoriaCreateInterna(**dict(AUDITORIA, direccion_ip=ip))
    assert error.value.errors(include_input=False)[0]["loc"] == ("direccion_ip",)


@pytest.mark.parametrize("detalle", [None, {}, [], "", {"dato": None}, {"dato": ""},
    {"datos": [1, 2.5, True, None, {"texto": "Revisión médica válida"}]}])
def test_json_valido_conserva_estructura(detalle):
    objeto = AuditoriaCreateInterna(**dict(AUDITORIA, detalle=detalle))
    assert objeto.detalle == detalle


@pytest.mark.parametrize("detalle", [{"texto": " \t\n"}, {"lista": ["\t"]}, {" ": 1}, {"": 1},
    {"password_hash": "dato"}, {"EMAIL_VERIFICATION_SECRET_KEY": "dato"}, {"codigo_hash": "a" * 64},
    {"codigo_verificacion": "012345"}, {"lista": [{"access_token": "dato"}]},
    {"dato": "Bearer token-sintetico"}, {"dato": "$2b$hash-sintetico"},
    {"dato": "eyJabc.abc.def"}, {"dato": "-----BEGIN PRIVATE KEY-----"}])
def test_json_rechaza_whitespace_y_secretos(detalle):
    with pytest.raises(ValidationError) as error:
        AuditoriaCreateInterna(**dict(AUDITORIA, detalle=detalle))
    assert error.value.errors(include_input=False)[0]["loc"] == ("detalle",)


@pytest.mark.parametrize("detalle", [float("nan"), float("inf"), {"dato": float("-inf")}, object()])
def test_json_incompatible_o_no_finito(detalle):
    with pytest.raises(ValidationError) as error:
        AuditoriaCreateInterna(**dict(AUDITORIA, detalle=detalle))
    assert error.value.errors(include_input=False)[0]["loc"][0] == "detalle"


@pytest.mark.parametrize("campo", ["id_usuario", "id_entidad"])
def test_ids_opcionales_y_estrictos(campo):
    assert AuditoriaCreateInterna(**dict(AUDITORIA, **{campo: None})).model_dump()[campo] is None
    for valor in [0, -1, True, "1"]:
        with pytest.raises(ValidationError) as error:
            AuditoriaCreateInterna(**dict(AUDITORIA, **{campo: valor}))
        assert error.value.errors(include_input=False)[0]["loc"] == (campo,)


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['id_usuario', 'entidad', 'id_entidad', 'detalle', 'direccion_ip']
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
