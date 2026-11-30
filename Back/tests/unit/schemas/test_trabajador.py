"""Contratos de trabajador: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.trabajador import (
    TrabajadorBase,
    TrabajadorCreate,
    TrabajadorUpdate,
    TrabajadorResponse,
)
from tests.unit.datos import TRABAJADOR, TRABAJADOR_RESPUESTA

CONTRATOS = [
    (TrabajadorBase, TRABAJADOR),
    (TrabajadorCreate, TRABAJADOR),
    (TrabajadorUpdate, {}),
    (TrabajadorResponse, TRABAJADOR_RESPUESTA),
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


@pytest.mark.parametrize("campo,maximo", [('nombres', 80), ('apellidos', 80), ('telefono', 20), ('cargo', 80), ('area', 80)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(TRABAJADOR)
    datos[campo] = "a" * maximo
    assert TrabajadorCreate(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert TrabajadorCreate(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert TrabajadorCreate(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            TrabajadorCreate(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


def test_actualizacion_vacia_y_omision():
    objeto = TrabajadorUpdate()
    assert objeto.model_fields_set == set()
    assert objeto.model_dump(exclude_unset=True) == {}


@pytest.mark.parametrize("campo", ['telefono', 'cargo', 'area'])
def test_actualizacion_null_permitido(campo):
    objeto = TrabajadorUpdate(**{campo: None})
    assert objeto.model_fields_set == {campo}
    assert objeto.model_dump(exclude_unset=True) == {campo: None}


@pytest.mark.parametrize("campo", ['id_empresa', 'tipo_documento', 'numero_documento', 'nombres', 'apellidos', 'fecha_nacimiento', 'sexo', 'correo', 'activo'])
def test_actualizacion_null_rechazado(campo):
    with pytest.raises(ValidationError) as error:
        TrabajadorUpdate(**{campo: None})
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == ()
    assert campo in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("activo", [True, False])
def test_activo_publico_estricto_valido(activo):
    assert TrabajadorCreate(**dict(TRABAJADOR, activo=activo)).activo is activo
    assert TrabajadorUpdate(activo=activo).model_dump(exclude_unset=True) == {"activo": activo}


@pytest.mark.parametrize("activo", [0, 1, "true", "false", None])
def test_activo_publico_invalido(activo):
    with pytest.raises(ValidationError) as error:
        TrabajadorCreate(**dict(TRABAJADOR, activo=activo))
    assert any(e["loc"] == ("activo",) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("activo", [0, 1])
def test_activo_respuesta_acepta_tinyint_orm(activo):
    from types import SimpleNamespace
    entidad = SimpleNamespace(**dict(TRABAJADOR_RESPUESTA, activo=activo))
    assert TrabajadorResponse.model_validate(entidad).activo is bool(activo)


@pytest.mark.parametrize("tipo,numero", [("DNI", "01234567"), ("CE", "A 123"), ("PASAPORTE", "AB-123"), ("CE", "a" * 15), ("PASAPORTE", "a" * 15)])
def test_documentos_validos(tipo, numero):
    objeto = TrabajadorCreate(**dict(TRABAJADOR, tipo_documento=tipo, numero_documento=numero))
    assert objeto.numero_documento == numero


@pytest.mark.parametrize("numero", ["1234567", "123456789", "1234567A", "1234567-", "１２３４５６７８", "١٢٣٤٥٦٧٨"])
def test_dni_invalido(numero):
    with pytest.raises(ValidationError) as error:
        TrabajadorCreate(**dict(TRABAJADOR, numero_documento=numero))
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and "DNI" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("tipo", ["CE", "PASAPORTE"])
def test_documento_extranjero_limites(tipo):
    for numero in ["", " ", "\t", "\n", "a" * 16, None]:
        with pytest.raises(ValidationError) as error:
            TrabajadorCreate(**dict(TRABAJADOR, tipo_documento=tipo, numero_documento=numero))
        assert error.value.errors(include_input=False)[0]["loc"] == ("numero_documento",)


@pytest.mark.parametrize("campo,valor", [("tipo_documento", "OTRO"), ("tipo_documento", "dni"),
    ("sexo", "X"), ("sexo", "m"), ("id_empresa", 0), ("id_empresa", True), ("id_empresa", "1")])
def test_campos_invalidos(campo, valor):
    with pytest.raises(ValidationError) as error:
        TrabajadorCreate(**dict(TRABAJADOR, **{campo: valor}))
    assert error.value.errors(include_input=False)[0]["loc"] == (campo,)


@pytest.mark.parametrize("sexo", ["M", "F"])
def test_sexos_validos(sexo):
    assert TrabajadorCreate(**dict(TRABAJADOR, sexo=sexo)).sexo.value == sexo


@pytest.mark.parametrize("hoy,nacimiento,valido", [
    ("2026-11-29", "2009-11-29", False), ("2026-11-29", "2008-11-30", False),
    ("2026-11-29", "2008-11-29", True), ("2026-11-29", "2008-11-28", True),
    ("2026-11-29", "1990-01-01", True), ("2026-11-29", "1950-01-01", True),
    ("2026-11-29", "2027-01-01", False), ("2027-01-01", "2009-01-02", False),
    ("2027-01-01", "2009-01-01", True), ("2026-02-28", "2008-02-29", False),
    ("2026-03-01", "2008-02-29", True), ("2026-11-29", "1000-01-01", True),
])
def test_edad_peru_controlada(monkeypatch, hoy, nacimiento, valido):
    from datetime import datetime, timezone, timedelta
    from app.schemas import _common
    referencia = datetime.fromisoformat(hoy).replace(tzinfo=timezone(timedelta(hours=-5)))
    monkeypatch.setattr(_common, "ahora_peru", lambda: referencia)
    datos = dict(TRABAJADOR, fecha_nacimiento=nacimiento)
    if valido:
        assert TrabajadorCreate(**datos).fecha_nacimiento.isoformat() == nacimiento
    else:
        with pytest.raises(ValidationError) as error:
            TrabajadorCreate(**datos)
        assert error.value.errors(include_input=False)[0]["loc"] == ("fecha_nacimiento",)


@pytest.mark.parametrize("nacimiento", ["2008-02-30", "2023-02-29", "0999-01-01", None])
def test_fecha_nacimiento_invalida(nacimiento):
    with pytest.raises(ValidationError) as error:
        TrabajadorCreate(**dict(TRABAJADOR, fecha_nacimiento=nacimiento))
    assert error.value.errors(include_input=False)[0]["loc"] == ("fecha_nacimiento",)


@pytest.mark.parametrize("verificado,fecha", [(False, None), (True, "2026-11-29T12:00:00")])
def test_correo_verificado_coherente(verificado, fecha):
    objeto = TrabajadorResponse(**dict(TRABAJADOR_RESPUESTA, correo_verificado=verificado, fecha_verificacion_correo=fecha))
    assert objeto.correo_verificado is verificado


@pytest.mark.parametrize("verificado,fecha", [(True, None), (False, "2026-11-29T12:00:00")])
def test_correo_verificado_incoherente(verificado, fecha):
    with pytest.raises(ValidationError) as error:
        TrabajadorResponse(**dict(TRABAJADOR_RESPUESTA, correo_verificado=verificado, fecha_verificacion_correo=fecha))
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == () and "correo" in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("contrato,datos", [(TrabajadorCreate, TRABAJADOR), (TrabajadorUpdate, {})])
@pytest.mark.parametrize("campo", ["correo_verificado", "fecha_verificacion_correo", "id_verificacion"])
def test_campos_de_verificacion_solo_backend(contrato, datos, campo):
    with pytest.raises(ValidationError) as error:
        contrato(**dict(datos, **{campo: True}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


def test_documento_parcial_y_defaults():
    datos = dict(TRABAJADOR)
    datos.pop("tipo_documento")
    datos.pop("activo")
    objeto = TrabajadorCreate(**datos)
    assert objeto.tipo_documento.value == "DNI" and objeto.activo is True
    parcial = TrabajadorUpdate(numero_documento="ABC")
    assert parcial.model_fields_set == {"numero_documento"}
    assert parcial.model_dump(exclude_unset=True) == {"numero_documento": "ABC"}
    assert TrabajadorUpdate(tipo_documento="CE").model_fields_set == {"tipo_documento"}


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['telefono', 'cargo', 'area', 'fecha_verificacion_correo']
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
