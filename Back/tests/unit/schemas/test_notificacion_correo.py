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
    assert set(salida) == {nombre for nombre, campo in contrato.model_fields.items() if not campo.exclude}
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
    campos_anulables = ['mensaje_error', 'fecha_envio', 'fecha_ultimo_intento', 'reserva_token', 'tipo_error']
    for campo in contrato.model_fields:
        entrada = dict(datos, **{campo: None})
        if campo in campos_anulables:
            assert getattr(contrato(**entrada), campo) is None
        else:
            with pytest.raises(ValidationError) as error:
                contrato(**entrada)
            detalle = error.value.errors(include_input=False)[0]
            if detalle["loc"] == ():
                # Parcial rechaza NULL antes de validar el campo individual.
                assert campo in str(detalle["ctx"]["error"])
            else:
                assert detalle["loc"] == (campo,)


@pytest.mark.parametrize("campo", ["fecha_ultimo_intento", "reserva_token", "tipo_error"])
def test_creacion_rechaza_campos_de_procesamiento(campo):
    with pytest.raises(ValidationError):
        NotificacionCorreoCreateInterno(**dict(NOTIFICACION, **{campo: None}))


@pytest.mark.parametrize("estado", ["CANCELADO", "PROCESANDO"])
@pytest.mark.parametrize("con_fecha", [False, True])
def test_nuevos_estados_conservan_check_fecha_envio(estado, con_fecha):
    from tests.unit.datos import FECHA
    datos = dict(NOTIFICACION_RESPUESTA, estado=estado, fecha_envio=FECHA if con_fecha else None)
    if con_fecha:
        with pytest.raises(ValidationError):
            NotificacionCorreoResponse(**datos)
    else:
        assert NotificacionCorreoResponse(**datos).estado.value == estado


def test_reserva_interna_oculta_y_respuesta_publica_desde_orm():
    from types import SimpleNamespace
    from tests.unit.datos import FECHA
    datos = dict(NOTIFICACION_ESTADO, estado="PROCESANDO", intentos=1,
                 fecha_ultimo_intento=FECHA, reserva_token="a" * 32)
    interno = NotificacionCorreoEstadoInterno(**datos)
    assert interno.reserva_token.get_secret_value() == "a" * 32
    assert "reserva_token" not in interno.model_dump()
    assert "a" * 32 not in repr(interno) + interno.model_dump_json()
    origen = SimpleNamespace(**dict(NOTIFICACION_RESPUESTA, **datos, tipo_error=None))
    publico = NotificacionCorreoResponse.model_validate(origen)
    assert publico.fecha_ultimo_intento == FECHA
    assert not {"reserva_token", "tipo_error"} & set(publico.model_dump())
    assert "a" * 32 not in publico.model_dump_json()


@pytest.mark.parametrize("cambios", [
    {"reserva_token": None}, {"fecha_ultimo_intento": None}, {"intentos": 0},
    {"tipo_error": "RECUPERABLE"}, {"fecha_envio": "2026-12-03T12:00:00"},
])
def test_reserva_interna_exige_coherencia(cambios):
    from tests.unit.datos import FECHA
    datos = dict(NOTIFICACION_ESTADO, estado="PROCESANDO", intentos=1,
                 fecha_ultimo_intento=FECHA, reserva_token="a" * 32)
    datos.update(cambios)
    with pytest.raises(ValidationError):
        NotificacionCorreoEstadoInterno(**datos)


@pytest.mark.parametrize("token", ["", "a" * 31, "a" * 33, "A" * 32, "g" * 32, " " * 32, 1, True])
def test_token_interno_formato_estricto(token):
    from tests.unit.datos import FECHA
    with pytest.raises(ValidationError):
        NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, estado="PROCESANDO", intentos=1,
                                               fecha_ultimo_intento=FECHA, reserva_token=token))


@pytest.mark.parametrize("estado", ["PENDIENTE", "ERROR", "ENVIADO", "CANCELADO"])
def test_token_no_permanece_fuera_de_procesando(estado):
    from tests.unit.datos import FECHA
    with pytest.raises(ValidationError):
        NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, estado=estado,
            fecha_envio=FECHA if estado == "ENVIADO" else None, reserva_token="a" * 32))


@pytest.mark.parametrize("tipo_error", [None, "RECUPERABLE", "PERMANENTE", "INCIERTO"])
def test_error_con_clasificacion_o_legado_desconocido(tipo_error):
    datos = dict(NOTIFICACION_ESTADO, estado="ERROR", intentos=255, tipo_error=tipo_error)
    assert NotificacionCorreoEstadoInterno(**datos).fecha_ultimo_intento is None


@pytest.mark.parametrize("estado", ["PENDIENTE", "ENVIADO", "CANCELADO"])
def test_tipo_error_solo_para_error(estado):
    from tests.unit.datos import FECHA
    with pytest.raises(ValidationError):
        NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, estado=estado,
            fecha_envio=FECHA if estado == "ENVIADO" else None, tipo_error="PERMANENTE"))


@pytest.mark.parametrize("estado", ["PENDIENTE", "ENVIADO", "ERROR"])
def test_legado_sin_fechas_ni_errores_inventados(estado):
    from tests.unit.datos import FECHA
    datos = dict(NOTIFICACION_ESTADO, estado=estado, intentos=255,
                 fecha_envio=FECHA if estado == "ENVIADO" else None)
    interno = NotificacionCorreoEstadoInterno(**datos)
    assert interno.fecha_ultimo_intento is None and interno.tipo_error is None and interno.reserva_token is None


@pytest.mark.parametrize("tipo_error", ["DESCONOCIDO", "recuperable", 1])
def test_tipo_error_desconocido_rechazado(tipo_error):
    with pytest.raises(ValidationError):
        NotificacionCorreoEstadoInterno(**dict(NOTIFICACION_ESTADO, estado="ERROR", tipo_error=tipo_error))
