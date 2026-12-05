"""Valores compartidos por modelos y esquemas, sin dependencias circulares."""

from enum import StrEnum


class RolNombre(StrEnum):
    ADMINISTRADOR = "ADMINISTRADOR"
    MEDICO_OCUPACIONAL = "MEDICO_OCUPACIONAL"
    EVALUADOR = "EVALUADOR"


class TipoEvaluacionCodigo(StrEnum):
    IMC = "IMC"
    SALTO_VERTICAL = "SALTO_VERTICAL"


class TipoDocumento(StrEnum):
    DNI = "DNI"
    CE = "CE"
    PASAPORTE = "PASAPORTE"


class Sexo(StrEnum):
    M = "M"
    F = "F"


class EstadoNotificacion(StrEnum):
    PENDIENTE = "PENDIENTE"
    ENVIADO = "ENVIADO"
    ERROR = "ERROR"
    PROCESANDO = "PROCESANDO"
    CANCELADO = "CANCELADO"


class TipoErrorNotificacion(StrEnum):
    RECUPERABLE = "RECUPERABLE"
    PERMANENTE = "PERMANENTE"
    INCIERTO = "INCIERTO"


class EstadoVerificacionCorreo(StrEnum):
    PENDIENTE = "PENDIENTE"
    VERIFICADO = "VERIFICADO"
    EXPIRADO = "EXPIRADO"
    CANCELADO = "CANCELADO"
    BLOQUEADO = "BLOQUEADO"


class EstadoAutorizacionSaltoVertical(StrEnum):
    AUTORIZADO = "AUTORIZADO"
    NO_AUTORIZADO = "NO_AUTORIZADO"


class TipoNotificacion(StrEnum):
    RESULTADO = "RESULTADO"
    CORRECCION = "CORRECCION"
