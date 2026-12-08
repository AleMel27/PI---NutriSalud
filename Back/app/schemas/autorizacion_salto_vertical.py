"""Decisiones inmutables y consultas; el estado efectivo se resolverá en servicio."""
from enum import StrEnum
from typing import Self

from pydantic import model_validator

from app.models.enums import EstadoAutorizacionSaltoVertical
from app.schemas._common import Entrada, Respuesta, IdInt, IdBig, Fecha, Texto500, ahora_peru


class EstadoAutorizacionEfectivo(StrEnum):
    PENDIENTE = "PENDIENTE"
    AUTORIZADO = "AUTORIZADO"
    NO_AUTORIZADO = "NO_AUTORIZADO"
    VENCIDO = "VENCIDO"


class AutorizacionVencimientoMixin:
    @model_validator(mode="after")
    def validar_vencimiento(self) -> Self:
        if self.fecha_vencimiento is not None:
            if self.estado != EstadoAutorizacionSaltoVertical.AUTORIZADO:
                raise ValueError("NO_AUTORIZADO no admite vencimiento")
            if self.fecha_vencimiento <= self.fecha_decision:
                raise ValueError("El vencimiento debe ser posterior a la decisión")
        return self


class AutorizacionSaltoVerticalCreate(Entrada):
    id_trabajador: IdInt
    estado: EstadoAutorizacionSaltoVertical
    observacion: Texto500
    fecha_vencimiento: Fecha | None = None

    @model_validator(mode="after")
    def validar_solicitud(self) -> Self:
        if self.estado == EstadoAutorizacionSaltoVertical.AUTORIZADO and self.fecha_vencimiento is None:
            raise ValueError("La autorización requiere fecha de vencimiento")
        if self.fecha_vencimiento is not None:
            if self.estado != EstadoAutorizacionSaltoVertical.AUTORIZADO:
                raise ValueError("NO_AUTORIZADO no admite vencimiento")
            # Hora actual generada en Perú; no se elimina tzinfo de una entrada.
            ahora = ahora_peru().replace(tzinfo=None)
            if self.fecha_vencimiento <= ahora:
                raise ValueError("El vencimiento debe ser posterior a la hora operacional")
        return self


class AutorizacionSaltoVerticalCreateInterno(AutorizacionVencimientoMixin, Entrada):
    """No hereda la validación contra hoy: admite leer/registrar datos históricos completos."""
    id_trabajador: IdInt
    id_medico: IdInt
    estado: EstadoAutorizacionSaltoVertical
    observacion: Texto500
    fecha_decision: Fecha
    fecha_vencimiento: Fecha | None = None


class AutorizacionSaltoVerticalResponse(AutorizacionVencimientoMixin, Respuesta):
    id_autorizacion: IdBig
    id_trabajador: IdInt
    id_medico: IdInt
    estado: EstadoAutorizacionSaltoVertical
    observacion: Texto500
    fecha_decision: Fecha
    fecha_vencimiento: Fecha | None


class AutorizacionSaltoVerticalHistorial(Respuesta):
    id_trabajador: IdInt
    autorizaciones: list[AutorizacionSaltoVerticalResponse]


class AutorizacionSaltoVerticalEstadoResumen(Respuesta):
    """Estado efectivo sin observaciones ni identificación del médico."""
    id_trabajador: IdInt
    estado: EstadoAutorizacionEfectivo


class AutorizacionSaltoVerticalEstadoResponse(Respuesta):
    """Sin consultas, ordenación ni cálculo de vigencia dentro de Pydantic."""
    id_trabajador: IdInt
    estado: EstadoAutorizacionEfectivo
    ultima_decision: AutorizacionSaltoVerticalResponse | None

    @model_validator(mode="after")
    def validar_estado_estructural(self) -> Self:
        decision = self.ultima_decision
        if self.estado == EstadoAutorizacionEfectivo.PENDIENTE:
            if decision is not None:
                raise ValueError("PENDIENTE implica ausencia de decisión")
        else:
            if decision is None or decision.id_trabajador != self.id_trabajador:
                raise ValueError("Se requiere la última decisión del mismo trabajador")
            if self.estado == EstadoAutorizacionEfectivo.NO_AUTORIZADO:
                if decision.estado != EstadoAutorizacionSaltoVertical.NO_AUTORIZADO:
                    raise ValueError("La decisión debe ser NO_AUTORIZADO")
            elif decision.estado != EstadoAutorizacionSaltoVertical.AUTORIZADO:
                raise ValueError("AUTORIZADO/VENCIDO requieren decisión AUTORIZADO")
            if self.estado == EstadoAutorizacionEfectivo.VENCIDO and decision.fecha_vencimiento is None:
                raise ValueError("VENCIDO requiere un vencimiento")
        return self
