"""Contratos de notificacion_correo: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.notificacion_correo import (
    NotificacionCorreoBase,
    NotificacionCorreoCreateInterno,
    NotificacionCorreoEstadoInterno,
    NotificacionCorreoResponse,
)
from tests.unit.datos import NOTIFICACION, NOTIFICACION_ESTADO, NOTIFICACION_RESPUESTA

CONTRATOS = [
    (NotificacionCorreoBase, NOTIFICACION),
    (NotificacionCorreoCreateInterno, NOTIFICACION),
    (NotificacionCorreoEstadoInterno, NOTIFICACION_ESTADO),
    (NotificacionCorreoResponse, NOTIFICACION_RESPUESTA),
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


@pytest.mark.parametrize("campo,maximo", [('asunto', 150)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(NOTIFICACION)
    datos[campo] = "a" * maximo
    assert NotificacionCorreoCreateInterno(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert NotificacionCorreoCreateInterno(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert NotificacionCorreoCreateInterno(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            NotificacionCorreoCreateInterno(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("tipo", ["RESULTADO", "CORRECCION"])
def test_tipos_validos(tipo):
    assert NotificacionCorreoCreateInterno(**dict(NOTIFICACION, tipo=tipo)).tipo.value == tipo


@pytest.mark.parametrize("campo,valor", [("tipo", "OTRO"), ("tipo", "resultado"), ("correo_destino", "sin-arroba"),
    ("asunto", None), ("id_evaluacion", 0)])
def test_campos_invalidos(campo, valor):
    with pytest.raises(ValidationError) as error:
        NotificacionCorreoCreateInterno(**dict(NOTIFICACION, **{campo: valor}))
    assert error.value.errors(include_input=False)[0]["loc"] == (campo,)


@pytest.mark.parametrize("estado,con_fecha,valido", [
    ("ENVIADO", True, True), ("ENVIADO", False, False),
    ("PENDIENTE", False, True), ("PENDIENTE", True, False),
    ("ERROR", False, True), ("ERROR", True, False),
])
def test_estado_fecha_envio(estado, con_fecha, valido):
    from tests.unit.datos import FECHA
    datos = dict(NOTIFICACION_ESTADO, estado=estado, fecha_envio=FECHA if con_fecha else None)
    if valido:
        assert NotificacionCorreoEstadoInterno(**datos).estado.value == estado
    else:
        with pytest.raises(ValidationError) as error:
            NotificacionCorreoEstadoInterno(**datos)
        detalle = error.value.errors(include_input=False)[0]
        assert detalle["loc"] == () and "ENVIADO" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("estado", ["OTRO", "enviado", None])
def test_estado_invalido(estado):
    with pytest.raises(ValidationError) as error:
        NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, estado=estado))
    assert error.value.errors(include_input=False)[0]["loc"] == ("estado",)


@pytest.mark.parametrize("intentos", [0, 3, 4, 255])
def test_intentos_capacidad_estructural(intentos):
    assert NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, intentos=intentos)).intentos == intentos


@pytest.mark.parametrize("intentos", [-1, 256, True, "1", None])
def test_intentos_invalidos(intentos):
    with pytest.raises(ValidationError) as error:
        NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, intentos=intentos))
    assert error.value.errors(include_input=False)[0]["loc"] == ("intentos",)


@pytest.mark.parametrize("mensaje", [None, "Error temporal", "a" * 255])
def test_mensaje_error_valido(mensaje):
    assert NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, mensaje_error=mensaje)).mensaje_error == mensaje


@pytest.mark.parametrize("mensaje", ["", " ", "\t", "\n", "a" * 256])
def test_mensaje_error_invalido(mensaje):
    with pytest.raises(ValidationError) as error:
        NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, mensaje_error=mensaje))
    assert error.value.errors(include_input=False)[0]["loc"] == ("mensaje_error",)


@pytest.mark.parametrize("campo", ["estado", "intentos", "fecha_envio", "mensaje_error", "id_notificacion"])
def test_creacion_no_administra_estado(campo):
    with pytest.raises(ValidationError) as error:
        NotificacionCorreoCreateInterno(**dict(NOTIFICACION, **{campo: None}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


def test_tipo_default_resultado():
    datos = dict(NOTIFICACION)
    datos.pop("tipo")
    assert NotificacionCorreoCreateInterno(**datos).tipo.value == "RESULTADO"


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['mensaje_error', 'fecha_envio']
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
