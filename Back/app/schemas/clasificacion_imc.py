"""Catálogo interno; el servicio comprobará superposición de rangos."""
from app.schemas._common import (
    Entrada, Parcial, Respuesta, IdTiny, UIntTiny, Texto40, Decimal52, RangoIMCMixin,
)


from app.schemas._common import omitido


class ClasificacionIMCBase(RangoIMCMixin, Entrada):
    nombre: Texto40
    imc_minimo: Decimal52
    imc_maximo: Decimal52
    orden: UIntTiny


class ClasificacionIMCCreateInterno(ClasificacionIMCBase):
    """Administración interna, sin inventar rangos médicos."""


class ClasificacionIMCUpdateInterno(RangoIMCMixin, Parcial):
    """Con un solo límite, el servicio validará contra el registro persistido."""
    nombre: Texto40 = omitido()
    imc_minimo: Decimal52 = omitido()
    imc_maximo: Decimal52 = omitido()
    orden: UIntTiny = omitido()


class ClasificacionIMCResponse(RangoIMCMixin, Respuesta):
    id_clasificacion: IdTiny
    nombre: Texto40
    imc_minimo: Decimal52
    imc_maximo: Decimal52
    orden: UIntTiny
