"""Contratos de usuario: datos sintéticos, sin servicios ni MySQL."""
import json

import pytest
from pydantic import ValidationError
from app.schemas.usuario import (
    UsuarioBase,
    UsuarioCreate,
    UsuarioUpdate,
    UsuarioPasswordUpdate,
    UsuarioResponse,
)
from tests.unit.datos import USUARIO, PASSWORD, USUARIO_RESPUESTA

CONTRATOS = [
    (UsuarioBase, USUARIO),
    (UsuarioCreate, dict(USUARIO, **PASSWORD)),
    (UsuarioUpdate, {}),
    (UsuarioPasswordUpdate, PASSWORD),
    (UsuarioResponse, USUARIO_RESPUESTA),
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


@pytest.mark.parametrize("campo,maximo", [('nombres', 80), ('apellidos', 80), ('nombre_usuario', 40)])
def test_textos_del_contrato(campo, maximo):
    datos = dict(dict(USUARIO, **PASSWORD))
    datos[campo] = "a" * maximo
    assert UsuarioCreate(**datos).model_dump()[campo] == "a" * maximo
    datos[campo] = "  Peña de la Cruz  "
    assert UsuarioCreate(**datos).model_dump()[campo] == "Peña de la Cruz"
    datos[campo] = "ñ"
    assert UsuarioCreate(**datos).model_dump()[campo] == "ñ"
    for valor in ["", " ", "\t", "\n", " \t\r\n ", "a" * (maximo + 1)]:
        datos[campo] = valor
        with pytest.raises(ValidationError) as error:
            UsuarioCreate(**datos)
        assert any(e["loc"] == (campo,) for e in error.value.errors(include_input=False))


def test_actualizacion_vacia_y_omision():
    objeto = UsuarioUpdate()
    assert objeto.model_fields_set == set()
    assert objeto.model_dump(exclude_unset=True) == {}


@pytest.mark.parametrize("campo", ['id_rol', 'nombres', 'apellidos', 'correo', 'nombre_usuario', 'activo'])
def test_actualizacion_null_rechazado(campo):
    with pytest.raises(ValidationError) as error:
        UsuarioUpdate(**{campo: None})
    detalle = error.value.errors(include_input=False)[0]
    assert detalle["loc"] == ()
    assert campo in str(detalle["ctx"]["error"])


@pytest.mark.parametrize("activo", [True, False])
def test_activo_publico_estricto_valido(activo):
    assert UsuarioCreate(**dict(dict(USUARIO, **PASSWORD), activo=activo)).activo is activo
    assert UsuarioUpdate(activo=activo).model_dump(exclude_unset=True) == {"activo": activo}


@pytest.mark.parametrize("activo", [0, 1, "true", "false", None])
def test_activo_publico_invalido(activo):
    with pytest.raises(ValidationError) as error:
        UsuarioCreate(**dict(dict(USUARIO, **PASSWORD), activo=activo))
    assert any(e["loc"] == ("activo",) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("activo", [0, 1])
def test_activo_respuesta_acepta_tinyint_orm(activo):
    from types import SimpleNamespace
    entidad = SimpleNamespace(**dict(USUARIO_RESPUESTA, activo=activo))
    assert UsuarioResponse.model_validate(entidad).activo is bool(activo)


@pytest.mark.parametrize("password", ["", "abcde", "      ", "\t" * 6, "\n" * 6, "a" * 73, "ñ" * 37, None])
def test_password_invalida(password):
    datos = dict(USUARIO, password=password)
    with pytest.raises(ValidationError) as error:
        UsuarioCreate(**datos)
    assert any(e["loc"] == ("password",) for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("password", ["abcdef", "abcdefg", "a" * 72, "ñ" * 36, "ñ" * 35 + "ab", "  ab  "])
def test_password_conservada_y_oculta(password):
    objeto = UsuarioCreate(**dict(USUARIO, password=password))
    assert objeto.password.get_secret_value() == password
    assert password not in repr(objeto)
    assert password not in objeto.model_dump_json()
    assert UsuarioPasswordUpdate(password=password).password.get_secret_value() == password


@pytest.mark.parametrize("id_rol", [0, -1, 256, True, "1", None])
def test_rol_usuario_invalido(id_rol):
    with pytest.raises(ValidationError) as error:
        UsuarioCreate(**dict(USUARIO, **PASSWORD, id_rol=id_rol))
    assert error.value.errors(include_input=False)[0]["loc"] == ("id_rol",)


@pytest.mark.parametrize("campo", ["password_hash", "fecha_creacion", "ultimo_acceso", "id_usuario"])
def test_campos_internos_rechazados(campo):
    with pytest.raises(ValidationError) as error:
        UsuarioCreate(**dict(USUARIO, **PASSWORD, **{campo: "valor"}))
    assert any(e["loc"] == (campo,) and e["type"] == "extra_forbidden" for e in error.value.errors(include_input=False))


def test_respuesta_no_expone_password_ni_hash():
    respuesta = UsuarioResponse(**dict(USUARIO_RESPUESTA, password="abcdef", password_hash="hash-sintetico"))
    assert "password" not in respuesta.model_dump()
    assert "password_hash" not in respuesta.model_dump()


@pytest.mark.parametrize("campo", ["id_rol", "nombres", "apellidos", "correo", "nombre_usuario", "password"])
def test_creacion_requiere_campos(campo):
    datos = dict(USUARIO, **PASSWORD)
    datos.pop(campo)
    with pytest.raises(ValidationError) as error:
        UsuarioCreate(**datos)
    assert any(e["loc"] == (campo,) and e["type"] == "missing" for e in error.value.errors(include_input=False))


@pytest.mark.parametrize("contrato,datos", CONTRATOS)
def test_null_segun_cada_campo_del_contrato(contrato, datos):
    campos_anulables = ['ultimo_acceso']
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
