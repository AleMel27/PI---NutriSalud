from pydantic import StrictBool
from app.schemas._common import (
    Entrada, Parcial, Respuesta, IdInt, Ruc, Correo, Fecha,
    Texto150, Texto100, Texto20, Texto200,
)


from app.schemas._common import omitido


class EmpresaBase(Entrada):
    ruc: Ruc
    razon_social: Texto150
    nombre_contacto: Texto100 | None = None
    correo_contacto: Correo | None = None
    telefono: Texto20 | None = None
    direccion: Texto200 | None = None
    activo: StrictBool = True


class EmpresaCreate(EmpresaBase):
    pass


class EmpresaUpdate(Parcial):
    ruc: Ruc = omitido()
    razon_social: Texto150 = omitido()
    nombre_contacto: Texto100 | None = None
    correo_contacto: Correo | None = None
    telefono: Texto20 | None = None
    direccion: Texto200 | None = None
    activo: StrictBool = omitido()


class EmpresaResponse(Respuesta):
    id_empresa: IdInt
    ruc: Ruc
    razon_social: Texto150
    nombre_contacto: Texto100 | None
    correo_contacto: Correo | None
    telefono: Texto20 | None
    direccion: Texto200 | None
    activo: bool
    fecha_creacion: Fecha
    fecha_actualizacion: Fecha
