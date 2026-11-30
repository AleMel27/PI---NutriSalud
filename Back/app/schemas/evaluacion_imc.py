"""Mediciones de entrada; los resultados se aportarán desde el servicio."""
from app.schemas._common import Entrada, Correccion, Respuesta, IdBig, IdTiny, Fecha, Texto255, Peso, Talla, Decimal52
from app.schemas.clasificacion_imc import ClasificacionIMCResponse
from app.schemas.evaluacion import EvaluacionBase, EvaluacionResponse


from app.schemas._common import omitido


class EvaluacionIMCBase(Entrada):
    peso_kg: Peso
    talla_m: Talla


class EvaluacionIMCCreate(EvaluacionBase, EvaluacionIMCBase):
    pass


class EvaluacionIMCUpdate(Correccion):
    fecha_evaluacion: Fecha = omitido()
    observaciones: Texto255 | None = None
    peso_kg: Peso = omitido()
    talla_m: Talla = omitido()


class EvaluacionIMCCreateInterno(EvaluacionIMCBase):
    id_evaluacion: IdBig
    imc: Decimal52
    id_clasificacion: IdTiny


class EvaluacionIMCResponse(Respuesta):
    id_evaluacion: IdBig
    evaluacion: EvaluacionResponse
    peso_kg: Peso
    talla_m: Talla
    imc: Decimal52
    id_clasificacion: IdTiny
    clasificacion: ClasificacionIMCResponse
