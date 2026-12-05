from unittest.mock import AsyncMock

import anyio
import aiosmtplib
import pytest
from fastapi_mail import FastMail, MessageSchema, MessageType
from pydantic import SecretStr

from app.core.config import Settings
from app.core.exceptions import AppError
from app.utils import correo


@pytest.fixture
def settings(monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", MAIL_ENABLED=True, MAIL_SERVER="smtp.example.com",
                        MAIL_FROM="nutrisalud@example.com", MAIL_USERNAME="ficticio", MAIL_PASSWORD="ficticia")
    monkeypatch.setattr(correo, "get_settings", lambda: settings)
    return settings


def test_configuracion_tls_y_certificados(settings):
    config = correo.configurar_correo()
    assert config.MAIL_STARTTLS and not config.MAIL_SSL_TLS
    assert config.VALIDATE_CERTS and config.USE_CREDENTIALS and config.MAIL_DEBUG == 0 and config.SUPPRESS_SEND == 0
    assert config.TEMPLATE_FOLDER.is_absolute()
    settings.MAIL_STARTTLS, settings.MAIL_SSL_TLS, settings.MAIL_USE_CREDENTIALS = False, True, False
    config = correo.configurar_correo()
    assert config.MAIL_SSL_TLS and not config.MAIL_STARTTLS and not config.USE_CREDENTIALS


@pytest.mark.parametrize("cambios", [{"MAIL_ENABLED": False}, {"MAIL_VALIDATE_CERTS": False}, {"MAIL_SERVER": ""},
    {"MAIL_FROM": ""}, {"MAIL_USERNAME": ""}, {"MAIL_PASSWORD": SecretStr("")}, {"MAIL_SSL_TLS": True}])
def test_configuracion_invalida_se_rechaza_sin_datos_sensibles(settings, cambios):
    for nombre, valor in cambios.items():
        setattr(settings, nombre, valor)
    with pytest.raises(AppError) as error:
        correo.configurar_correo()
    assert (error.value.status_code, error.value.code) == (503, "CORREO_NO_DISPONIBLE")
    assert "smtp.example.com" not in str(error.value) and "ficticia" not in str(error.value)


def test_envio_utiliza_loop_existente_y_transporte_simulado(settings, monkeypatch):
    transporte = AsyncMock()
    monkeypatch.setattr(FastMail, "send_message", transporte)
    config = correo.configurar_correo()
    datos = {"nombre": "Persona sintética", "codigo": "012345", "minutos": 17}
    async def ejecutar():
        await anyio.to_thread.run_sync(correo.enviar_correo, config, "persona@example.com", "Verificación", "verificacion_correo.html", datos)
    anyio.run(ejecutar)
    mensaje, plantilla = transporte.call_args.args
    assert [destino.email for destino in mensaje.recipients] == ["persona@example.com"] and mensaje.subtype == MessageType.html
    assert mensaje.template_body == datos and plantilla == "verificacion_correo.html"
    transporte.assert_awaited_once()


def test_fallo_smtp_no_expone_mensaje_original(settings, monkeypatch, caplog):
    monkeypatch.setattr(FastMail, "send_message", AsyncMock(side_effect=RuntimeError("token y credencial ficticios")))
    async def ejecutar():
        await anyio.to_thread.run_sync(correo.enviar_correo, correo.configurar_correo(), "persona@example.com", "Prueba", "verificacion_correo.html", {})
    with pytest.raises(AppError) as error:
        anyio.run(ejecutar)
    assert error.value.code == "CORREO_NO_DISPONIBLE"
    assert "credencial" not in str(error.value) and "credencial" not in caplog.text


def test_llamada_fuera_de_worker_no_crea_un_loop_implicito(settings, monkeypatch):
    transporte = AsyncMock()
    monkeypatch.setattr(FastMail, "send_message", transporte)
    with pytest.raises(AppError) as error:
        correo.enviar_correo(correo.configurar_correo(), "persona@example.com", "Prueba", "verificacion_correo.html", {})
    assert error.value.code == "CORREO_NO_DISPONIBLE"
    transporte.assert_not_awaited()


def test_plantilla_real_autoescape_y_vencimiento_configurable(settings):
    config = correo.configurar_correo()
    mensaje = MessageSchema(subject="Prueba", recipients=["persona@example.com"], subtype=MessageType.html,
                            template_body={"nombre": '<script>alert("prueba")</script>', "codigo": "012345", "minutos": 17})
    preparado = anyio.run(FastMail(config).get_message, mensaje, "verificacion_correo.html")
    html = next(parte.get_payload(decode=True).decode("utf-8") for parte in preparado.walk() if parte.get_content_type() == "text/html")
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "012345" in html and "17 minutos" in html and "NutriSalud" in html
    assert "<script" not in html and "http://" not in html and "https://" not in html


@pytest.mark.parametrize("rechazado", [False, True])
def test_transporte_smtp_realmente_esperado_y_rechazo_saneado(settings, monkeypatch, rechazado, caplog):
    # Se ejecutan FastMail, Connection y Jinja2 reales; únicamente SMTP es simulado.
    conectar, autenticar, cerrar = AsyncMock(), AsyncMock(), AsyncMock()
    enviar = AsyncMock(side_effect=RuntimeError("rechazo SMTP ficticio confidencial") if rechazado else None)
    for nombre, simulado in [("connect", conectar), ("login", autenticar), ("send_message", enviar), ("quit", cerrar)]:
        monkeypatch.setattr(aiosmtplib.SMTP, nombre, simulado)

    async def ejecutar():
        await anyio.to_thread.run_sync(
            correo.enviar_correo, correo.configurar_correo(), "persona@example.com", "Verificación",
            "verificacion_correo.html", {"nombre": "<Persona>", "codigo": "012345", "minutos": 10},
        )

    if rechazado:
        with pytest.raises(AppError) as error:
            anyio.run(ejecutar)
        assert (error.value.status_code, error.value.code) == (503, "CORREO_NO_DISPONIBLE")
        assert "confidencial" not in str(error.value) + caplog.text
    else:
        anyio.run(ejecutar)
    for simulado in [conectar, autenticar, enviar, cerrar]:
        simulado.assert_awaited_once()
    mensaje = enviar.call_args.args[0]
    html = next(parte.get_payload(decode=True).decode("utf-8") for parte in mensaje.walk()
                if parte.get_content_type() == "text/html")
    assert "&lt;Persona&gt;" in html and "012345" in html and "10 minutos" in html
