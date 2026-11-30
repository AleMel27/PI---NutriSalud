from typing import Annotated, Generic, TypeVar

from pydantic import BeforeValidator, Field, field_validator

from app.core.config import get_settings
from app.schemas._common import Entrada

T = TypeVar("T")


def entero_http(value: int | str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("Se requiere un número entero")
    return int(value)


EnteroHTTP = Annotated[int, BeforeValidator(entero_http)]


class PaginacionParams(Entrada):
    page: Annotated[EnteroHTTP, Field(ge=1)] = 1
    size: Annotated[EnteroHTTP, Field(ge=1)] = Field(
        default_factory=lambda: get_settings().DEFAULT_PAGE_SIZE, validate_default=True,
    )

    @field_validator("size")
    @classmethod
    def limitar_tamanio(cls, value: int) -> int:
        if value > get_settings().MAX_PAGE_SIZE:
            raise ValueError("El tamaño supera MAX_PAGE_SIZE")
        return value


class RespuestaPaginada(Entrada, Generic[T]):
    items: list[T]
    page: Annotated[EnteroHTTP, Field(ge=1)]
    size: Annotated[EnteroHTTP, Field(ge=1)]
    total: Annotated[EnteroHTTP, Field(ge=0)]
    total_pages: Annotated[EnteroHTTP, Field(ge=0)]
