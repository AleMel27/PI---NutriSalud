from typing import TypeVar

from app.schemas.paginacion import PaginacionParams, RespuestaPaginada

T = TypeVar("T")


def calcular_offset(params: PaginacionParams) -> int:
    return (params.page - 1) * params.size


def calcular_total_pages(total: int, size: int) -> int:
    return (total + size - 1) // size


def construir_paginacion(items: list[T], total: int, params: PaginacionParams) -> RespuestaPaginada[T]:
    return RespuestaPaginada[T](
        items=items, page=params.page, size=params.size, total=total,
        total_pages=calcular_total_pages(total, params.size),
    )
