import pytest

from app.utils.respuestas import respuesta_error, respuesta_exitosa


@pytest.mark.parametrize("data", [{"id": 1}, [{"id": 1}], [], None, {"items": [], "total": 0}])
def test_respuesta_exitosa_con_datos_publicos(data):
    result = respuesta_exitosa("Consulta realizada correctamente", data)
    assert type(result) is dict
    assert result == {"success": True, "message": "Consulta realizada correctamente", "data": data}
    assert result["success"] is True
    assert set(result) == {"success", "message", "data"}


def test_respuesta_exitosa_sin_datos():
    assert respuesta_exitosa("Operación realizada correctamente") == {
        "success": True, "message": "Operación realizada correctamente", "data": None,
    }


def test_respuesta_error_sin_campos_innecesarios():
    result = respuesta_error("El recurso solicitado no fue encontrado", "RECURSO_NO_ENCONTRADO")
    assert type(result) is dict
    assert result == {
        "success": False, "message": "El recurso solicitado no fue encontrado", "code": "RECURSO_NO_ENCONTRADO",
    }
    assert result["success"] is False
    assert set(result) == {"success", "message", "code"}
