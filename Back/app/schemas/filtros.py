from typing import Annotated

from pydantic import Field, model_validator

from app.models.enums import EstadoNotificacion, TipoNotificacion
from app.schemas._common import Entrada, Fecha, Texto30, Texto50, texto
from app.schemas.paginacion import EnteroHTTP

IdTinyHTTP = Annotated[EnteroHTTP, Field(gt=0, le=255)]
IdIntHTTP = Annotated[EnteroHTTP, Field(gt=0, le=4294967295)]
IdBigHTTP = Annotated[EnteroHTTP, Field(gt=0, le=18446744073709551615)]
Busqueda = texto(150)


class UsuarioFiltros(Entrada):
    id_rol: IdTinyHTTP | None = None
    activo: bool | None = None


class EmpresaFiltros(Entrada):
    busqueda: Busqueda | None = None
    activo: bool | None = None


class TrabajadorFiltros(Entrada):
    busqueda: Busqueda | None = None
    id_empresa: IdIntHTTP | None = None
    activo: bool | None = None
    correo_verificado: bool | None = None


class _Periodo(Entrada):
    desde: Fecha | None = None
    hasta: Fecha | None = None

    @model_validator(mode="after")
    def validar_periodo(self):
        # Los repositories consultan [desde, hasta), en hora peruana sin tzinfo.
        if self.desde is not None and self.hasta is not None and self.desde > self.hasta:
            raise ValueError("desde no puede ser posterior a hasta")
        return self


class EvaluacionFiltros(_Periodo):
    id_trabajador: IdIntHTTP | None = None
    id_tipo_evaluacion: IdTinyHTTP | None = None
    id_empresa: IdIntHTTP | None = None


class AuditoriaFiltros(_Periodo):
    id_usuario: IdIntHTTP | None = None
    accion: Texto30 | None = None
    entidad: Texto50 | None = None
    id_entidad: IdBigHTTP | None = None


class NotificacionFiltros(Entrada):
    id_evaluacion: IdBigHTTP | None = None
    estado: EstadoNotificacion | None = None
    tipo: TipoNotificacion | None = None
