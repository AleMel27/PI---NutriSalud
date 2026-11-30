"""Auditoría interna; el saneamiento de secretos requiere también control del emisor."""
import re
from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Any
from pydantic import JsonValue, field_validator
from app.schemas._common import Entrada, Respuesta, IdInt, IdBig, Texto30, Texto50, Fecha


class AuditoriaBase(Entrada):
    id_usuario: IdInt | None = None
    accion: Texto30
    entidad: Texto50 | None = None
    id_entidad: IdBig | None = None
    detalle: JsonValue | None = None
    direccion_ip: str | None = None

    @field_validator("direccion_ip", mode="before")
    @classmethod
    def validar_ip(cls, value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, (str, IPv4Address, IPv6Address)):
            raise ValueError("La IP debe ser IPv4 o IPv6")
        raw = str(value).strip()
        if "%" in raw:
            raise ValueError("No se admiten identificadores de zona IPv6")
        result = str(ip_address(raw))
        if len(result) > 45:
            raise ValueError("La IP supera 45 caracteres")
        return result

    @field_validator("detalle")
    @classmethod
    def rechazar_secretos(cls, value: JsonValue | None) -> JsonValue | None:
        """Bloquea claves sensibles conocidas y marcadores obvios, no detecta todo secreto."""
        prohibidas = {"password", "passwordhash", "contrasena", "contraseña", "token", "accesstoken", "refreshtoken", "authorization", "privatekey", "claveprivada", "jwtsecretkey", "secret", "secreto", "codigohash", "codigoverificacion", "emailverificationsecretkey"}
        def revisar(item: JsonValue) -> None:
            if isinstance(item, dict):
                for key, child in item.items():
                    if not key.strip():
                        raise ValueError("Las claves JSON no pueden ser vacías ni solo espacios")
                    normalizada = re.sub(r"[\s_-]", "", key.casefold())
                    if any(word in normalizada for word in prohibidas):
                        raise ValueError("El detalle no puede contener claves sensibles")
                    revisar(child)
            elif isinstance(item, list):
                for child in item:
                    revisar(child)
            elif isinstance(item, str):
                # Conservar JSON vacío/null; rechazar texto de whitespace no vacío.
                if item and not item.strip():
                    raise ValueError("El detalle no admite texto compuesto solo por espacios")
                if re.search(r"-----BEGIN .*PRIVATE KEY-----|\bBearer\s+|\$2[aby]\$|\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", item, re.IGNORECASE):
                    raise ValueError("El detalle contiene un marcador de secreto")
        revisar(value)
        return value


class AuditoriaCreateInterna(AuditoriaBase):
    """No aceptar auditorías arbitrarias desde el cliente."""


class AuditoriaResponse(AuditoriaBase, Respuesta):
    id_auditoria: IdBig
    fecha: Fecha
