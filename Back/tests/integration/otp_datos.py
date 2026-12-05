from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import verificacion_correo_repository
from app.schemas.verificacion_correo import VerificacionCorreoConfirmacion, VerificacionCorreoSolicitud
from app.services import verificacion_correo_service as servicio
from app.utils import otp, correo
from tests.integration.et_datos import actores_et, roles_rbac


@pytest.fixture
def entorno_otp(db, datos, actores_et, monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", MAIL_ENABLED=True, MAIL_SERVER="smtp.example.com",
                        MAIL_FROM="origen@example.com", MAIL_USERNAME="ficticio", MAIL_PASSWORD="ficticia",
                        EMAIL_VERIFICATION_SECRET_KEY="otp-ficticia-de-integracion-de-32-bytes")
    for modulo in [servicio, otp, correo]:
        monkeypatch.setattr(modulo, "get_settings", lambda: settings)
    reloj = SimpleNamespace(ahora=datos.fecha)
    monkeypatch.setattr(servicio, "ahora_peru", lambda: reloj.ahora.replace(tzinfo=timezone(timedelta(hours=-5))))
    buzón = []
    enviar_real = correo.enviar_correo
    def transporte(configuracion, destinatario, asunto, plantilla, contenido):
        buzón.append(SimpleNamespace(destinatario=destinatario, codigo=SecretStr(contenido["codigo"]),
                                    minutos=contenido["minutos"], nombre=contenido["nombre"]))
    monkeypatch.setattr(correo, "enviar_correo", transporte)
    trabajador_id, empresa_id, direccion = datos.trabajador.id_trabajador, datos.empresa.id_empresa, datos.trabajador.correo
    db.commit()
    return SimpleNamespace(settings=settings, reloj=reloj, buzon=buzón, actores=dict(actores_et),
                           trabajador_id=trabajador_id, empresa_id=empresa_id, correo=direccion,
                           enviar_real=enviar_real, transporte=transporte)


def solicitud(entorno):
    return VerificacionCorreoSolicitud(id_trabajador=entorno.trabajador_id, correo_destino=entorno.correo)


def confirmacion(entorno, codigo):
    return VerificacionCorreoConfirmacion(**solicitud(entorno).model_dump(), codigo=codigo)


def crear_solicitud(db, entorno, *, creada=None, estado="PENDIENTE", intentos=0, codigo=None, correo_destino=None):
    codigo = codigo or otp.generar_codigo()
    inicio = creada or entorno.reloj.ahora
    registro = verificacion_correo_repository.registrar(db, VerificacionCorreo(
        id_trabajador=entorno.trabajador_id, correo_destino=correo_destino or entorno.correo,
        codigo_hash="0" * 64, estado=estado, intentos=intentos, fecha_creacion=inicio,
        fecha_expiracion=inicio + timedelta(minutes=entorno.settings.EMAIL_VERIFICATION_EXPIRE_MINUTES),
        fecha_verificacion=inicio if estado == "VERIFICADO" else None,
    ))
    registro.codigo_hash = otp.calcular_hmac(codigo, id_trabajador=registro.id_trabajador,
        correo=registro.correo_destino, id_verificacion=registro.id_verificacion)
    db.flush()
    return registro, codigo
