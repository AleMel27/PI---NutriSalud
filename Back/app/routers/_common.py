from typing import Annotated, TypeVar

from fastapi import Depends, Path
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import obtener_usuario_actual
from app.dependencies.roles import requerir_roles
from app.models.enums import RolNombre
from app.models.usuario import Usuario
from app.schemas.filtros import (UsuarioFiltros, EmpresaFiltros, TrabajadorFiltros,
    EvaluacionFiltros, AuditoriaFiltros, NotificacionFiltros)
from app.schemas.paginacion import PaginacionParams

Db = Annotated[Session, Depends(get_db)]
Actor = Annotated[Usuario, Depends(obtener_usuario_actual)]
Admin = Annotated[Usuario, Depends(requerir_roles(RolNombre.ADMINISTRADOR))]
Medico = Annotated[Usuario, Depends(requerir_roles(RolNombre.MEDICO_OCUPACIONAL))]
Clinico = Annotated[Usuario, Depends(requerir_roles(RolNombre.MEDICO_OCUPACIONAL, RolNombre.EVALUADOR))]
RegistroTrabajador = Annotated[Usuario, Depends(requerir_roles(RolNombre.ADMINISTRADOR, RolNombre.EVALUADOR))]
Gestion = Annotated[Usuario, Depends(requerir_roles(RolNombre.ADMINISTRADOR, RolNombre.MEDICO_OCUPACIONAL))]
IdTinyRuta = Annotated[int, Path(gt=0, le=255)]
IdIntRuta = Annotated[int, Path(gt=0, le=4294967295)]
IdBigRuta = Annotated[int, Path(gt=0, le=18446744073709551615)]

# FastAPI recibe un solo modelo Query por listado; filtros y paginación se separan aquí.
class UsuarioConsulta(UsuarioFiltros, PaginacionParams):
    pass

class EmpresaConsulta(EmpresaFiltros, PaginacionParams):
    pass

class TrabajadorConsulta(TrabajadorFiltros, PaginacionParams):
    pass

class EvaluacionConsulta(EvaluacionFiltros, PaginacionParams):
    pass

class AuditoriaConsulta(AuditoriaFiltros, PaginacionParams):
    pass

class NotificacionConsulta(NotificacionFiltros, PaginacionParams):
    pass

T = TypeVar('T')

def separar_paginacion(consulta, clase_filtro: type[T]) -> tuple[T, PaginacionParams]:
    filtros = clase_filtro.model_validate(consulta.model_dump(exclude={'page', 'size'}))
    return filtros, PaginacionParams(page=consulta.page, size=consulta.size)
