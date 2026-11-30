"""Catálogo de tipos oficiales, administrado internamente."""
from app.models.enums import TipoEvaluacionCodigo
from app.schemas._common import Entrada, Respuesta, IdTiny, Texto60, Texto150


class TipoEvaluacionBase(Entrada):
    codigo: TipoEvaluacionCodigo
    nombre: Texto60
    descripcion: Texto150 | None = None


class TipoEvaluacionCreateInterno(TipoEvaluacionBase):
    """No exponer como entrada pública."""


class TipoEvaluacionResponse(Respuesta):
    id_tipo_evaluacion: IdTiny
    codigo: TipoEvaluacionCodigo
    nombre: Texto60
    descripcion: Texto150 | None
