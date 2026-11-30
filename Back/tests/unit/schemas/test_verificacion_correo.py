"""Contratos de verificacion_correo: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.verificacion_correo import (
    VerificacionCorreoSolicitud,
    VerificacionCorreoConfirmacion,
    VerificacionCorreoReenvio,
    VerificacionCorreoCreateInterno,
    VerificacionCorreoEstadoInterno,
    VerificacionCorreoResponse,
)
from tests.unit.datos import SOLICITUD, VERIFICACION, VERIFICACION_ESTADO, VERIFICACION_RESPUESTA

CONTRATOS = [
    (VerificacionCorreoSolicitud, SOLICITUD),
    (VerificacionCorreoConfirmacion, dict(SOLICITUD, codigo="012345")),
    (VerificacionCorreoReenvio, SOLICITUD),
    (VerificacionCorreoCreateInterno, VERIFICACION),
    (VerificacionCorreoEstadoInterno, VERIFICACION_ESTADO),
    (VerificacionCorreoResponse, VERIFICACION_RESPUESTA),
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


@pytest.mark.parametrize("codigo", ["123456", "012345"])
def test_codigo_valido_y_protegido(codigo):
    objeto = VerificacionCorreoConfirmacion(**dict(SOLICITUD, codigo=codigo))
    assert objeto.codigo.get_secret_value() == codigo
    assert codigo not in repr(objeto) and codigo not in objeto.model_dump_json()
    campo = objeto.model_json_schema()["properties"]["codigo"]
    assert campo["writeOnly"] is True and campo["format"] == "password"


@pytest.mark.parametrize("codigo", ["12345", "1234567", "12AB56", "12345-", "123 56", " 123456", "123456\n", "１２３４５６", "١٢٣٤٥٦", 123456, None])
def test_codigo_invalido(codigo):
    with pytest.raises(ValidationError) as error:
        VerificacionCorreoConfirmacion(**dict(SOLICITUD, codigo=codigo))
    assert error.value.errors(include_input=False)[0]["loc"] == ("codigo",)
    if isinstance(codigo, str) and codigo:
        assert codigo not in str(error.value)


@pytest.mark.parametrize("codigo_hash", ["a" * 64, "ABCDEF0123456789" * 4])
def test_hash_valido_protegido(codigo_hash):
    objeto = VerificacionCorreoCreateInterno(**dict(VERIFICACION, codigo_hash=codigo_hash))
    assert objeto.codigo_hash.get_secret_value() == codigo_hash
    assert codigo_hash not in repr(objeto) and codigo_hash not in objeto.model_dump_json()
    assert "codigo_hash" not in VerificacionCorreoResponse.model_fields
    assert "codigo" not in VerificacionCorreoResponse.model_fields


@pytest.mark.parametrize("codigo_hash", ["a" * 63, "a" * 65, "g" * 64, " " * 64, 123, None])
def test_hash_invalido(codigo_hash):
    with pytest.raises(ValidationError) as error:
        VerificacionCorreoCreateInterno(**dict(VERIFICACION, codigo_hash=codigo_hash))
    assert error.value.errors(include_input=False)[0]["loc"] == ("codigo_hash",)


@pytest.mark.parametrize("estado", ["PENDIENTE", "VERIFICADO", "EXPIRADO", "CANCELADO", "BLOQUEADO"])
def test_estados_verificacion_validos(estado):
    from tests.unit.datos import FECHA
    datos = dict(VERIFICACION, estado=estado, fecha_verificacion=FECHA if estado == "VERIFICADO" else None)
    assert VerificacionCorreoCreateInterno(**datos).estado.value == estado


@pytest.mark.parametrize("estado", ["OTRO", "pendiente", None])
def test_estados_verificacion_invalidos(estado):
    with pytest.raises(ValidationError) as error:
        VerificacionCorreoCreateInterno(**dict(VERIFICACION, estado=estado))
    assert error.value.errors(include_input=False)[0]["loc"] == ("estado",)


@pytest.mark.parametrize("estado,desfase,regla", [
    ("VERIFICADO", None, "Solo VERIFICADO"), ("PENDIENTE", 0, "Solo VERIFICADO"),
    ("EXPIRADO", 0, "Solo VERIFICADO"), ("CANCELADO", 0, "Solo VERIFICADO"),
    ("BLOQUEADO", 0, "Solo VERIFICADO"), ("VERIFICADO", -1, "entre la creación"),
    ("VERIFICADO", 600, "entre la creación"), ("VERIFICADO", 601, "entre la creación"),
])
def test_estado_y_fecha_incoherentes(estado, desfase, regla):
    from datetime import timedelta
    from tests.unit.datos import FECHA
    fecha = None if desfase is None else FECHA + timedelta(seconds=desfase)
    with pytest.raises(ValidationError) as error:
        VerificacionCorreoCreateInterno(**dict(VERIFICACION, estado=estado, fecha_verificacion=fecha))
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and regla in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("segundos", [0, 1, 599])
def test_fecha_verificacion_intervalo_valido(segundos):
    from datetime import timedelta
    from tests.unit.datos import FECHA
    fecha = FECHA + timedelta(seconds=segundos)
    assert VerificacionCorreoCreateInterno(**dict(VERIFICACION, estado="VERIFICADO", fecha_verificacion=fecha)).fecha_verificacion == fecha


@pytest.mark.parametrize("desfase", [0, -1])
def test_expiracion_no_posterior(desfase):
    from datetime import timedelta
    from tests.unit.datos import FECHA
    with pytest.raises(ValidationError) as error:
        VerificacionCorreoCreateInterno(**dict(VERIFICACION, fecha_expiracion=FECHA + timedelta(seconds=desfase)))
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and "expiración" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("intentos", [0, 1, 5, 6, 255])
def test_intentos_estructurales_validos(intentos):
    assert VerificacionCorreoEstadoInterno(**dict(VERIFICACION_ESTADO, intentos=intentos)).intentos == intentos


@pytest.mark.parametrize("intentos", [-1, 256, True, False, "1", None])
def test_intentos_invalidos(intentos):
    with pytest.raises(ValidationError) as error:
        VerificacionCorreoEstadoInterno(**dict(VERIFICACION_ESTADO, intentos=intentos))
    assert error.value.errors(include_input=False)[0]["loc"] == ("intentos",)


@pytest.mark.parametrize("campo", ["estado", "intentos", "fecha_creacion", "fecha_expiracion", "codigo_hash", "id_verificacion"])
def test_solicitud_rechaza_internos(campo):
    with pytest.raises(ValidationError) as error:
        VerificacionCorreoSolicitud(**dict(SOLICITUD, **{campo: "dato"}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


def test_defaults_creacion_interna():
    datos = dict(VERIFICACION)
    datos.pop("estado")
    datos.pop("intentos")
    datos.pop("fecha_verificacion")
    objeto = VerificacionCorreoCreateInterno(**datos)
    assert objeto.estado.value == "PENDIENTE" and objeto.intentos == 0
    assert objeto.fecha_verificacion is None


@pytest.mark.parametrize("contrato", [VerificacionCorreoSolicitud, VerificacionCorreoReenvio])
@pytest.mark.parametrize("id_trabajador", [0, -1, True, "1", 1.0, 4294967296, None])
def test_solicitudes_id_trabajador_invalido(contrato, id_trabajador):
    with pytest.raises(ValidationError) as error:
        contrato(**dict(SOLICITUD, id_trabajador=id_trabajador))
    assert error.value.errors(include_input=False)[0]["loc"] == ("id_trabajador",)


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['fecha_verificacion']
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
