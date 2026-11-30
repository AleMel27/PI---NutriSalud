"""Base común: crear públicamente solo mediante un esquema con detalle."""
from app.schemas._common import Entrada, Respuesta, IdInt, IdTiny, IdBig, Fecha, Texto255


class EvaluacionBase(Entrada):
    id_trabajador: IdInt
    fecha_evaluacion: Fecha
    observaciones: Texto255 | None = None


class EvaluacionCreateInterna(EvaluacionBase):
    """El servicio debe aportar usuario autenticado, tipo correcto y detalle atómico."""
    id_tipo_evaluacion: IdTiny
    id_usuario_registro: IdInt


class EvaluacionResponse(Respuesta):
    id_evaluacion: IdBig
    id_trabajador: IdInt
    id_tipo_evaluacion: IdTiny
    id_usuario_registro: IdInt
    fecha_evaluacion: Fecha
    observaciones: Texto255 | None
    fecha_registro: Fecha
