"""Estadística de muestras ya reducidas; no sustituye cálculos clínicos Decimal."""
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext
import math

import numpy as np
import pandas as pd


def normalizar_json(valor):
    """Salida nueva: números a2 decimales, faltantes null, fechas ISO; sin índices."""
    if valor is None or valor is pd.NA or valor is pd.NaT:
        return None
    if isinstance(valor, pd.DataFrame):
        if not valor.columns.is_unique or not all(isinstance(c, str) for c in valor.columns):
            raise ValueError('Se requieren columnas únicas de texto')
        return normalizar_json(valor.to_dict(orient='records'))
    if isinstance(valor, (pd.Series, pd.Index, np.ndarray)):
        return normalizar_json(valor.tolist())
    if isinstance(valor, Mapping):
        if not all(isinstance(k, str) for k in valor):
            raise ValueError('Se requieren claves JSON de texto')
        return {k: normalizar_json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [normalizar_json(v) for v in valor]
    if isinstance(valor, np.datetime64):
        return None if np.isnat(valor) else pd.Timestamp(valor).isoformat()
    if isinstance(valor, np.timedelta64):
        return None if np.isnat(valor) else pd.Timedelta(valor).isoformat()
    if isinstance(valor, timedelta):
        return pd.Timedelta(valor).isoformat()
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()  # Conservar zona si existe; nunca descartarla silenciosamente.
    if isinstance(valor, (bool, np.bool_)):
        return bool(valor)
    if isinstance(valor, (int, np.integer)):
        return int(valor)
    if isinstance(valor, (float, np.floating, Decimal)):
        if isinstance(valor, Decimal) and not valor.is_finite():
            return None
        numero = float(valor)
        if not math.isfinite(numero):
            return None
        decimal = valor if isinstance(valor, Decimal) else Decimal(str(numero))
        with localcontext() as contexto:
            contexto.prec = max(28, decimal.adjusted() + 4)
            return float(decimal.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
    if isinstance(valor, str):
        return valor
    raise TypeError('Tipo no compatible con salida estadística JSON')


def _vector(valores):
    if isinstance(valores, (str, bytes, Mapping, pd.DataFrame)):
        raise ValueError('Se requiere una muestra numérica unidimensional')
    try:
        datos = list(valores)
        if any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, Decimal, np.integer, np.floating)) for v in datos):
            raise ValueError('La muestra contiene valores no numéricos')
        arreglo = np.array(datos, dtype=np.float64, copy=True)
        if not np.isfinite(arreglo).all():
            raise ValueError('La muestra contiene valores no finitos')
        if any(original != 0 and convertido == 0 for original, convertido in zip(datos, arreglo)):
            raise ValueError('La conversión numérica no debe perder valores como ceros')
        return arreglo
    except (TypeError, OverflowError) as error:
        raise ValueError('La muestra no es representable numéricamente') from None


def resumir_valores(valores) -> dict:
    arreglo = _vector(valores)
    if not arreglo.size:
        return dict(cantidad=0, promedio=None, mediana=None, minimo=None, maximo=None,
                    desviacion_estandar=None, percentil_25=None, percentil_50=None, percentil_75=None)
    try:
        with np.errstate(over='raise', invalid='raise'):
            p25, p50, p75 = np.percentile(arreglo, [25, 50, 75], method='linear')
            promedio = np.mean(arreglo)
            salida = dict(cantidad=int(arreglo.size), promedio=promedio, mediana=p50,
                minimo=np.min(arreglo), maximo=np.max(arreglo), desviacion_estandar=np.std(arreglo, ddof=0, mean=promedio),
                percentil_25=p25, percentil_50=p50, percentil_75=p75)
    except FloatingPointError:
        raise ValueError('La muestra excede la capacidad del cálculo estadístico') from None
    return normalizar_json(salida)


def calcular_variacion(inicial, final) -> dict:
    datos = _vector(v for v in (inicial, final) if v is not None)
    if datos.size != 2:
        return dict(absoluta=None, porcentual=None)
    try:
        with np.errstate(over='raise', invalid='raise', divide='raise'):
            diferencia = datos[1] - datos[0]
            porcentaje = None if datos[0] == 0 else diferencia / datos[0] * 100
    except FloatingPointError:
        raise ValueError('La variación excede la capacidad del cálculo estadístico') from None
    return normalizar_json(dict(absoluta=diferencia, porcentual=porcentaje))
