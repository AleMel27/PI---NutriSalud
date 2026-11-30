"""Tipos y políticas compartidos: validación local, sin acceso a servicios ni BD."""

from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from decimal import Decimal
from typing import Annotated, Any, Self, get_args

from pydantic import (
    AfterValidator, BaseModel, BeforeValidator, ConfigDict, EmailStr, Field,
    SecretStr, StringConstraints, model_validator,
)


try:
    ZONA_PERU = ZoneInfo("America/Lima")
    ZONA_PERU_IANA_DISPONIBLE = True
except ZoneInfoNotFoundError:
    # Alternativa local para fechas actuales; no sustituye el historial IANA.
    ZONA_PERU = timezone(timedelta(hours=-5), name="America/Lima (UTC-5)")
    ZONA_PERU_IANA_DISPONIBLE = False


def ahora_peru() -> datetime:
    return datetime.now(ZONA_PERU)


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, allow_inf_nan=False)


class Respuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True, hide_input_in_errors=True, allow_inf_nan=False)


class Parcial(Entrada):
    """Usar model_dump(exclude_unset=True); no persistir defaults omitidos."""

    @model_validator(mode="before")
    @classmethod
    def rechazar_null_obligatorio(cls, data: Any) -> Any:
        if isinstance(data, Mapping):
            # Los campos no anulables tienen tipo T y default None solo para omisión.
            for name, field in cls.model_fields.items():
                if name in data and data[name] is None:
                    if type(None) not in get_args(field.annotation):
                        raise ValueError(f"{name} no admite NULL")
        return data


def omitido() -> Any:
    """Omisión sin default NULL en JSON Schema; NULL explícito se valida aparte."""
    return Field(default_factory=lambda: None, validate_default=False)


def texto(maximo: int) -> Any:
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=maximo)]


def sin_booleano(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("No se admiten booleanos como mediciones")
    return value


def correo_sin_espacios(value: Any) -> Any:
    if not isinstance(value, str):
        raise ValueError("El correo debe ser texto")
    value = value.strip()
    if any(char.isspace() for char in value):
        raise ValueError("El correo no admite espacios internos")
    return value


def correo_longitud(value: str) -> str:
    if len(value) > 120:
        raise ValueError("El correo supera los 120 caracteres")
    return value


def password_texto(value: Any) -> Any:
    if not isinstance(value, (str, SecretStr)):
        raise ValueError("La contraseña debe ser texto")
    return value


def validar_password(value: SecretStr) -> SecretStr:
    raw = value.get_secret_value()
    if not raw.strip():
        raise ValueError("La contraseña debe contener contenido distinto de espacios en blanco")
    if len(raw) < 6:
        raise ValueError("La contraseña requiere al menos 6 caracteres")
    if len(raw.encode("utf-8")) > 72:
        raise ValueError("La contraseña no puede superar 72 bytes UTF-8")
    return value


def escala_2(value: Decimal) -> Decimal:
    if value.as_tuple().exponent < -2:
        raise ValueError("Se admiten como máximo 2 posiciones decimales, sin redondeo")
    return value


def escala_1(value: Decimal) -> Decimal:
    if value.as_tuple().exponent < -1:
        raise ValueError("Se admite como máximo 1 posición decimal, sin redondeo")
    return value


def nacimiento_pasado(value: date) -> date:
    hoy = ahora_peru().date()
    edad = hoy.year - value.year - ((hoy.month, hoy.day) < (value.month, value.day))
    # El 29 de febrero cumple años el 1 de marzo en años no bisiestos.
    if value > hoy or edad < 18:
        raise ValueError("El trabajador debe tener al menos 18 años cumplidos en Perú")
    return value


def fecha_mysql(value: datetime) -> datetime:
    if value.tzinfo is not None:
        raise ValueError("MySQL DATETIME requiere hora operacional peruana sin zona explícita; no se descarta tzinfo")
    if value.year < 1000:
        raise ValueError("DATETIME fuera del rango MySQL (1000–9999)")
    if value.microsecond:
        raise ValueError("DATETIME sin precisión fraccionaria no admite microsegundos")
    return value


def fecha_date_mysql(value: date) -> date:
    if value.year < 1000:
        raise ValueError("DATE fuera del rango MySQL (1000–9999)")
    return value


IdTiny = Annotated[int, Field(strict=True, gt=0, le=255)]
IdInt = Annotated[int, Field(strict=True, gt=0, le=4294967295)]
IdBig = Annotated[int, Field(strict=True, gt=0, le=18446744073709551615)]
UIntTiny = Annotated[int, Field(strict=True, ge=0, le=255)]
Correo = Annotated[EmailStr, BeforeValidator(correo_sin_espacios), AfterValidator(correo_longitud), Field(max_length=120)]
Password = Annotated[SecretStr, BeforeValidator(password_texto), AfterValidator(validar_password)]
Nacimiento = Annotated[date, AfterValidator(fecha_date_mysql), AfterValidator(nacimiento_pasado)]
Fecha = Annotated[datetime, AfterValidator(fecha_mysql)]
Ruc = Annotated[str, StringConstraints(strip_whitespace=True, min_length=11, max_length=11, pattern=r"^[0-9]{11}$")]
Decimal52 = Annotated[Decimal, BeforeValidator(sin_booleano), Field(max_digits=5, decimal_places=2, allow_inf_nan=False), AfterValidator(escala_2)]
Peso = Annotated[Decimal52, Field(ge=Decimal("20"), le=Decimal("300"))]
Talla = Annotated[Decimal, BeforeValidator(sin_booleano), Field(max_digits=3, decimal_places=2, ge=Decimal("1.00"), le=Decimal("2.50"), allow_inf_nan=False), AfterValidator(escala_2)]
Alcance = Annotated[Decimal, BeforeValidator(sin_booleano), Field(max_digits=5, decimal_places=1, gt=0, allow_inf_nan=False), AfterValidator(escala_1)]
Decimal51 = Annotated[Decimal, BeforeValidator(sin_booleano), Field(max_digits=5, decimal_places=1, allow_inf_nan=False), AfterValidator(escala_1)]
Decimal82 = Annotated[Decimal, BeforeValidator(sin_booleano), Field(max_digits=8, decimal_places=2, allow_inf_nan=False), AfterValidator(escala_2)]
Texto15 = texto(15)
Texto20 = texto(20)
Texto30 = texto(30)
Texto40 = texto(40)
Texto50 = texto(50)
Texto60 = texto(60)
Texto80 = texto(80)
Texto100 = texto(100)
Texto150 = texto(150)
Texto200 = texto(200)
AlcancePie = Annotated[Alcance, Field(ge=Decimal("100.0"), le=Decimal("350.0"))]
AlcanceSalto = Annotated[Alcance, Field(ge=Decimal("100.0"), le=Decimal("500.0"))]
AlturaSalto = Annotated[Decimal51, Field(ge=Decimal("0.1"), le=Decimal("150.0"))]
Texto255 = texto(255)
Texto500 = texto(500)


class Correccion(Parcial):
    """El servicio excluirá el motivo del detalle y comparará los valores persistidos."""
    motivo_correccion: Texto500

    @model_validator(mode="after")
    def exigir_cambios(self) -> Self:
        if not (self.model_fields_set - {"motivo_correccion"}):
            raise ValueError("La corrección requiere al menos un campo a modificar")
        return self


class RangoIMCMixin:
    @model_validator(mode="after")
    def validar_rango_imc(self) -> Self:
        if self.imc_minimo is not None and self.imc_maximo is not None:
            if self.imc_minimo >= self.imc_maximo:
                raise ValueError("imc_minimo debe ser menor que imc_maximo")
        return self


class AlcancesMixin:
    @model_validator(mode="after")
    def validar_alcances(self) -> Self:
        if self.alcance_pie_cm is not None and self.alcance_salto_cm is not None:
            diferencia = self.alcance_salto_cm - self.alcance_pie_cm
            if not Decimal("0") < diferencia <= Decimal("150"):
                raise ValueError("El salto debe superar el alcance de pie en un máximo de 150 cm")
        return self
