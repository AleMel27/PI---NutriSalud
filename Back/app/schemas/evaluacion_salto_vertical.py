"""Límites físicos preliminares de API, sin CHECK adicionales en el ORM."""
from app.schemas._common import (
    Entrada, Correccion, Respuesta, IdBig, Fecha, Texto255, Peso, AlcancePie, AlcanceSalto, AlturaSalto,
    Decimal82, AlcancesMixin,
)
from app.schemas.evaluacion import EvaluacionBase, EvaluacionResponse


from app.schemas._common import omitido


class EvaluacionSaltoVerticalBase(AlcancesMixin, Entrada):
    peso_kg: Peso
    alcance_pie_cm: AlcancePie
    alcance_salto_cm: AlcanceSalto


class EvaluacionSaltoVerticalCreate(EvaluacionBase, EvaluacionSaltoVerticalBase):
    pass


class EvaluacionSaltoVerticalUpdate(AlcancesMixin, Correccion):
    """Con un solo alcance, validar el par con el registro persistido en servicio."""
    fecha_evaluacion: Fecha = omitido()
    observaciones: Texto255 | None = None
    peso_kg: Peso = omitido()
    alcance_pie_cm: AlcancePie = omitido()
    alcance_salto_cm: AlcanceSalto = omitido()


class EvaluacionSaltoVerticalCreateInterno(EvaluacionSaltoVerticalBase):
    id_autorizacion: IdBig
    id_evaluacion: IdBig
    altura_salto_cm: AlturaSalto
    potencia_pico_w: Decimal82


class EvaluacionSaltoVerticalResponse(AlcancesMixin, Respuesta):
    id_autorizacion: IdBig
    id_evaluacion: IdBig
    evaluacion: EvaluacionResponse
    peso_kg: Peso
    alcance_pie_cm: AlcancePie
    alcance_salto_cm: AlcanceSalto
    altura_salto_cm: AlturaSalto
    potencia_pico_w: Decimal82
