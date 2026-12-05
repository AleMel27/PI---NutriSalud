"""Cálculos individuales; límites y escala de entrada validados por los schemas."""
from decimal import Decimal, ROUND_HALF_UP, localcontext

from app.core.exceptions import AppError


def _exigir_decimales(*valores: Decimal) -> None:
    if any(not isinstance(valor, Decimal) or not valor.is_finite() for valor in valores):
        raise AppError(422, "Los datos de la solicitud no son válidos", "ERROR_VALIDACION")


def calcular_imc(peso_kg: Decimal, talla_m: Decimal) -> Decimal:
    _exigir_decimales(peso_kg, talla_m)
    with localcontext(prec=28):
        return (peso_kg / talla_m ** 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calcular_altura_salto(alcance_pie_cm: Decimal, alcance_salto_cm: Decimal) -> Decimal:
    _exigir_decimales(alcance_pie_cm, alcance_salto_cm)
    with localcontext(prec=28):
        return (alcance_salto_cm - alcance_pie_cm).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def calcular_potencia(peso_kg: Decimal, altura_cm: Decimal) -> Decimal:
    _exigir_decimales(peso_kg, altura_cm)
    with localcontext(prec=28):
        potencia = Decimal("60.7") * altura_cm + Decimal("45.3") * peso_kg - Decimal("2055")
        resultado = potencia.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if resultado <= 0:
        raise AppError(422, "Los datos de la solicitud no son válidos", "ERROR_VALIDACION")
    return resultado
