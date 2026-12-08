"""Contratos de autorizacion_salto_vertical: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.autorizacion_salto_vertical import (
    AutorizacionSaltoVerticalCreate,
    AutorizacionSaltoVerticalCreateInterno,
    AutorizacionSaltoVerticalResponse,
    AutorizacionSaltoVerticalHistorial,
    AutorizacionSaltoVerticalEstadoResponse,
)
from tests.unit.datos import AUTORIZACION_PUBLICA, AUTORIZACION, AUTORIZACION_RESPUESTA

CONTRATOS = [
    (AutorizacionSaltoVerticalCreate, AUTORIZACION_PUBLICA),
    (AutorizacionSaltoVerticalCreateInterno, AUTORIZACION),
    (AutorizacionSaltoVerticalResponse, AUTORIZACION_RESPUESTA),
    (AutorizacionSaltoVerticalHistorial, dict(id_trabajador=1, autorizaciones=[AUTORIZACION_RESPUESTA])),
    (AutorizacionSaltoVerticalEstadoResponse, dict(id_trabajador=1, estado="PENDIENTE", ultima_decision=None)),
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


@pytest.mark.parametrize("campo,maximo", [('observacion', 500)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(AUTORIZACION_PUBLICA)
    datos[campo] = "a" * maximo
    assert AutorizacionSaltoVerticalCreate(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert AutorizacionSaltoVerticalCreate(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert AutorizacionSaltoVerticalCreate(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            AutorizacionSaltoVerticalCreate(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("estado", ["AUTORIZADO", "NO_AUTORIZADO"])
def test_decisiones_validas(estado):
    assert AutorizacionSaltoVerticalCreate(**dict(AUTORIZACION_PUBLICA, estado=estado, fecha_vencimiento=AUTORIZACION_PUBLICA["fecha_vencimiento"] if estado == "AUTORIZADO" else None)).estado.value == estado


@pytest.mark.parametrize("estado", ["PENDIENTE", "VENCIDO", "OTRO", "autorizado", None])
def test_estados_no_persistidos_rechazados(estado):
    with pytest.raises(ValidationError) as error:
        AutorizacionSaltoVerticalCreateInterno(**dict(AUTORIZACION, estado=estado))
    assert error.value.errors(include_input=False)[0]["loc"] == ("estado",)


@pytest.mark.parametrize("estado,desfase,regla", [
    ("AUTORIZADO", -1, "posterior"), ("AUTORIZADO", 0, "posterior"),
    ("NO_AUTORIZADO", 1, "NO_AUTORIZADO"),
])
def test_vencimiento_interno_invalido(estado, desfase, regla):
    from datetime import timedelta
    from tests.unit.datos import FECHA
    with pytest.raises(ValidationError) as error:
        AutorizacionSaltoVerticalCreateInterno(**dict(AUTORIZACION, estado=estado, fecha_vencimiento=FECHA + timedelta(seconds=desfase)))
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and regla in str(detalle["ctx"]["error"])


def test_vencimiento_interno_posterior():
    from datetime import timedelta
    from tests.unit.datos import FECHA
    fecha = FECHA + timedelta(seconds=1)
    assert AutorizacionSaltoVerticalCreateInterno(**dict(AUTORIZACION, fecha_vencimiento=fecha)).fecha_vencimiento == fecha


@pytest.mark.parametrize("estado,desfase,valido", [("AUTORIZADO", None, False), ("NO_AUTORIZADO", None, True),
    ("AUTORIZADO", -1, False), ("AUTORIZADO", 0, False), ("AUTORIZADO", 1, True), ("NO_AUTORIZADO", 1, False)])
def test_vencimiento_publico_hora_peru(monkeypatch, estado, desfase, valido):
    from datetime import timedelta, timezone
    from tests.unit.datos import FECHA
    import app.schemas.autorizacion_salto_vertical as modulo
    monkeypatch.setattr(modulo, "ahora_peru", lambda: FECHA.replace(tzinfo=timezone(timedelta(hours=-5))))
    fecha = None if desfase is None else FECHA + timedelta(seconds=desfase)
    datos = dict(AUTORIZACION_PUBLICA, estado=estado, fecha_vencimiento=fecha)
    if valido:
        assert AutorizacionSaltoVerticalCreate(**datos).fecha_vencimiento == fecha
    else:
        with pytest.raises(ValidationError) as error:
            AutorizacionSaltoVerticalCreate(**datos)
        detalle = error.value.errors(include_input=False)[0]
        regla = "NO_AUTORIZADO" if estado == "NO_AUTORIZADO" else ("vencimiento" if desfase is None else "posterior")
        assert detalle["loc"] == () and regla in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("campo", ["id_medico", "fecha_decision", "id_autorizacion"])
def test_campos_backend_rechazados(campo):
    with pytest.raises(ValidationError) as error:
        AutorizacionSaltoVerticalCreate(**dict(AUTORIZACION_PUBLICA, **{campo: 1}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("estado", ["PENDIENTE", "AUTORIZADO", "NO_AUTORIZADO", "VENCIDO"])
def test_estados_efectivos_validos(estado):
    from datetime import timedelta
    from tests.unit.datos import FECHA
    decision = None
    if estado != "PENDIENTE":
        decision = dict(AUTORIZACION_RESPUESTA)
        if estado == "NO_AUTORIZADO":
            decision["estado"] = "NO_AUTORIZADO"
        if estado == "VENCIDO":
            decision["fecha_vencimiento"] = FECHA + timedelta(days=1)
    objeto = AutorizacionSaltoVerticalEstadoResponse(id_trabajador=1, estado=estado, ultima_decision=decision)
    assert objeto.estado.value == estado


@pytest.mark.parametrize("estado,decision,regla", [
    ("PENDIENTE", AUTORIZACION_RESPUESTA, "ausencia"),
    ("AUTORIZADO", None, "última decisión"), ("NO_AUTORIZADO", None, "última decisión"), ("VENCIDO", None, "última decisión"),
    ("AUTORIZADO", dict(AUTORIZACION_RESPUESTA, id_trabajador=2), "mismo trabajador"),
    ("AUTORIZADO", dict(AUTORIZACION_RESPUESTA, estado="NO_AUTORIZADO"), "AUTORIZADO/VENCIDO"),
    ("NO_AUTORIZADO", AUTORIZACION_RESPUESTA, "NO_AUTORIZADO"),
    ("VENCIDO", AUTORIZACION_RESPUESTA, "vencimiento"),
])
def test_estado_efectivo_estructura_invalida(estado, decision, regla):
    with pytest.raises(ValidationError) as error:
        AutorizacionSaltoVerticalEstadoResponse(id_trabajador=1, estado=estado, ultima_decision=decision)
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and regla in str(detalle["ctx"]["error"])


def test_historial_conserva_decisiones_y_orden_recibido():
    import app.schemas as schemas
    decisiones = [AUTORIZACION_RESPUESTA, dict(AUTORIZACION_RESPUESTA, id_autorizacion=2, estado="NO_AUTORIZADO")]
    objeto = AutorizacionSaltoVerticalHistorial(id_trabajador=1, autorizaciones=decisiones)
    assert [d.id_autorizacion for d in objeto.autorizaciones] == [1, 2]
    assert not hasattr(schemas, "AutorizacionSaltoVerticalUpdate")
    assert AutorizacionSaltoVerticalHistorial(id_trabajador=1, autorizaciones=[]).autorizaciones == []


@pytest.mark.parametrize("id_trabajador", [0, -1, True, "1", 1.0, 4294967296, None])
def test_id_trabajador_invalido(id_trabajador):
    with pytest.raises(ValidationError) as error:
        AutorizacionSaltoVerticalCreate(**dict(AUTORIZACION_PUBLICA, id_trabajador=id_trabajador))
    assert error.value.errors(include_input=False)[0]["loc"] == ("id_trabajador",)


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['fecha_vencimiento', 'ultima_decision']
    for campo in contrato.model_fields:
        entrada = dict(datos, **{campo: None})
        if contrato is AutorizacionSaltoVerticalCreate and campo == 'fecha_vencimiento':
            with pytest.raises(ValidationError, match="requiere fecha de vencimiento"):
                contrato(**entrada)
            continue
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
