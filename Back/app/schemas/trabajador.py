import re
from typing import Self
from pydantic import StrictBool, model_validator
from app.models.enums import Sexo, TipoDocumento
from app.schemas._common import (
    Entrada, Parcial, Respuesta, IdInt, Texto15, Texto80, Texto20, Correo, Fecha, Nacimiento,
)


from app.schemas._common import omitido


class DocumentoMixin:
    @model_validator(mode="after")
    def validar_documento(self) -> Self:
        if self.tipo_documento == TipoDocumento.DNI and self.numero_documento is not None:
            if re.fullmatch(r"[0-9]{8}", self.numero_documento) is None:
                raise ValueError("El DNI debe contener exactamente 8 dígitos ASCII")
        return self


class TrabajadorBase(DocumentoMixin, Entrada):
    id_empresa: IdInt
    tipo_documento: TipoDocumento = TipoDocumento.DNI
    numero_documento: Texto15
    nombres: Texto80
    apellidos: Texto80
    fecha_nacimiento: Nacimiento
    sexo: Sexo
    correo: Correo
    telefono: Texto20 | None = None
    cargo: Texto80 | None = None
    area: Texto80 | None = None
    activo: StrictBool = True


class TrabajadorCreate(TrabajadorBase):
    pass


class TrabajadorUpdate(DocumentoMixin, Parcial):
    """Si falta parte del par documento, el servicio validará con el dato persistido."""
    id_empresa: IdInt = omitido()
    tipo_documento: TipoDocumento = omitido()
    numero_documento: Texto15 = omitido()
    nombres: Texto80 = omitido()
    apellidos: Texto80 = omitido()
    fecha_nacimiento: Nacimiento = omitido()
    sexo: Sexo = omitido()
    correo: Correo = omitido()
    telefono: Texto20 | None = None
    cargo: Texto80 | None = None
    area: Texto80 | None = None
    activo: StrictBool = omitido()


class TrabajadorResponse(DocumentoMixin, Respuesta):
    correo_verificado: bool
    fecha_verificacion_correo: Fecha | None

    @model_validator(mode="after")
    def validar_verificacion_correo(self) -> Self:
        if self.correo_verificado != (self.fecha_verificacion_correo is not None):
            raise ValueError("El correo verificado requiere fecha y el no verificado la excluye")
        return self

    id_trabajador: IdInt
    id_empresa: IdInt
    tipo_documento: TipoDocumento
    numero_documento: Texto15
    nombres: Texto80
    apellidos: Texto80
    fecha_nacimiento: Nacimiento
    sexo: Sexo
    correo: Correo
    telefono: Texto20 | None
    cargo: Texto80 | None
    area: Texto80 | None
    activo: bool
    fecha_creacion: Fecha
    fecha_actualizacion: Fecha
