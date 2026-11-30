from typing import Generic, Literal, TypeVar

from app.schemas._common import Entrada

T = TypeVar("T")


class RespuestaExitosa(Entrada, Generic[T]):
    success: Literal[True]
    message: str
    data: T


class RespuestaError(Entrada):
    success: Literal[False]
    message: str
    code: str
