from sqlalchemy.orm import Session

from app.models.usuario import Usuario
from app.schemas.dashboard import DashboardFiltros
from app.services import dashboard_service


def general(db: Session, filtros: DashboardFiltros, *, actor: Usuario, periodo='mes') -> str:
    return dashboard_service.general(db, filtros, actor=actor, periodo=periodo).model_dump_json()


def imc(db: Session, filtros: DashboardFiltros, *, actor: Usuario, periodo='mes') -> str:
    return dashboard_service.imc(db, filtros, actor=actor, periodo=periodo).model_dump_json()


def salto_vertical(db: Session, filtros: DashboardFiltros, *, actor: Usuario, periodo='mes') -> str:
    return dashboard_service.salto_vertical(db, filtros, actor=actor, periodo=periodo).model_dump_json()
