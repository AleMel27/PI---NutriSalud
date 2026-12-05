from anyio import from_thread
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType

from app.core.config import BACKEND_ROOT, get_settings
from app.core.exceptions import AppError


def configurar_correo() -> ConnectionConfig:
    try:
        settings = get_settings()
        settings.validar_coherencia()
        if not settings.MAIL_ENABLED or not settings.MAIL_VALIDATE_CERTS:
            raise ValueError("Correo deshabilitado o configuración insegura")
        return ConnectionConfig(
            MAIL_USERNAME=settings.MAIL_USERNAME, MAIL_PASSWORD=settings.MAIL_PASSWORD,
            MAIL_FROM=settings.MAIL_FROM, MAIL_FROM_NAME=settings.MAIL_FROM_NAME,
            MAIL_SERVER=settings.MAIL_SERVER, MAIL_PORT=settings.MAIL_PORT,
            MAIL_STARTTLS=settings.MAIL_STARTTLS, MAIL_SSL_TLS=settings.MAIL_SSL_TLS,
            USE_CREDENTIALS=settings.MAIL_USE_CREDENTIALS, VALIDATE_CERTS=True,
            TEMPLATE_FOLDER=BACKEND_ROOT / "app" / "templates" / "emails", MAIL_DEBUG=0, SUPPRESS_SEND=0,
        )
    except Exception:
        raise AppError(503, "El servicio de correo no está disponible temporalmente", "CORREO_NO_DISPONIBLE") from None


def enviar_correo(configuracion: ConnectionConfig, destinatario: str, asunto: str, plantilla: str, datos: dict) -> None:
    # Los services síncronos se ejecutan en el worker de AnyIO de FastAPI.
    try:
        mensaje = MessageSchema(subject=asunto, recipients=[destinatario], template_body=datos, subtype=MessageType.html)
        from_thread.run(FastMail(configuracion).send_message, mensaje, plantilla)
    except Exception:
        raise AppError(503, "El servicio de correo no está disponible temporalmente", "CORREO_NO_DISPONIBLE") from None
