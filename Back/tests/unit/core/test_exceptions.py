import pytest

from app.core.exceptions import AppError


def test_app_error_conserva_datos_y_puede_capturarse():
    error = AppError(404, "El trabajador no fue encontrado", "TRABAJADOR_NO_ENCONTRADO")
    assert error.status_code == 404
    assert error.message == "El trabajador no fue encontrado"
    assert error.code == "TRABAJADOR_NO_ENCONTRADO"
    assert str(error) == error.message
    with pytest.raises(AppError) as captured:
        raise error
    assert captured.value is error
