from typing import Literal

from pydantic import Field, model_validator

from app.schemas.dashboard import DashboardFiltros, DashboardGeneral, CumplimientoNotificaciones, Cantidad


class DashboardConsulta(DashboardFiltros):
    periodo: Literal['dia', 'mes'] = 'mes'


class DashboardGeneralAPI(DashboardGeneral):
    # Si falta evidencia histórica no hay porcentaje global fiable.
    notificaciones: CumplimientoNotificaciones | None = Field(default_factory=CumplimientoNotificaciones)
    notificaciones_cohorte_demostrada: CumplimientoNotificaciones | None = None
    evaluaciones_sin_evidencia: Cantidad = 0

    @model_validator(mode='after')
    def validar_evidencia(self):
        if self.evaluaciones_sin_evidencia:
            cohorte = self.notificaciones_cohorte_demostrada
            if self.notificaciones is not None or cohorte is None:
                raise ValueError('Una cohorte incompleta no permite informar el cumplimiento global')
            if cohorte.evaluaciones_registradas - cohorte.evaluaciones_elegibles != self.evaluaciones_sin_evidencia:
                raise ValueError('La cantidad sin evidencia no corresponde a la cohorte')
        elif (self.notificaciones is None or self.notificaciones_cohorte_demostrada is not None
              or self.notificaciones.evaluaciones_registradas != self.notificaciones.evaluaciones_elegibles):
            raise ValueError('El cumplimiento global exige evidencia completa')
        return self
