"""Catálogo interno. La unicidad se comprueba en servicio y MySQL."""
from app.models.enums import RolNombre
from app.schemas._common import Entrada, Respuesta, IdTiny, Texto150


class RolBase(Entrada):
    nombre: RolNombre
    descripcion: Texto150 | None = None


class RolCreateInterno(RolBase):
    """No exponer como entrada de un endpoint público."""


class RolResponse(Respuesta):
    id_rol: IdTiny
    nombre: RolNombre
    descripcion: Texto150 | None
