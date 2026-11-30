"""No se acepta password_hash en entradas ni se incluye en respuestas."""
from pydantic import StrictBool
from app.schemas._common import (
    Entrada, Parcial, Respuesta, IdTiny, IdInt, Texto80, Texto40, Correo, Password, Fecha,
)


from app.schemas._common import omitido


class UsuarioBase(Entrada):
    id_rol: IdTiny
    nombres: Texto80
    apellidos: Texto80
    correo: Correo
    nombre_usuario: Texto40
    activo: StrictBool = True


class UsuarioCreate(UsuarioBase):
    password: Password


class UsuarioUpdate(Parcial):
    id_rol: IdTiny = omitido()
    nombres: Texto80 = omitido()
    apellidos: Texto80 = omitido()
    correo: Correo = omitido()
    nombre_usuario: Texto40 = omitido()
    activo: StrictBool = omitido()


class UsuarioPasswordUpdate(Entrada):
    password: Password


class UsuarioResponse(Respuesta):
    id_usuario: IdInt
    id_rol: IdTiny
    nombres: Texto80
    apellidos: Texto80
    correo: Correo
    nombre_usuario: Texto40
    activo: bool
    ultimo_acceso: Fecha | None
    fecha_creacion: Fecha
    fecha_actualizacion: Fecha
