from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.enums import TipoDocumento
from app.models.trabajador import Trabajador


def buscar_por_id(db: Session, id_trabajador: int, *, bloquear: bool = False) -> Trabajador | None:
    if bloquear:
        return db.get(Trabajador, id_trabajador, with_for_update=True, populate_existing=True)
    return db.get(Trabajador, id_trabajador)


def buscar_por_documento(db: Session, tipo_documento: TipoDocumento, numero_documento: str) -> Trabajador | None:
    return db.scalar(select(Trabajador).where(Trabajador.tipo_documento == tipo_documento,
                                               Trabajador.numero_documento == numero_documento))


def buscar_por_correo(db: Session, correo: str) -> Trabajador | None:
    return db.scalar(select(Trabajador).where(Trabajador.correo == correo))


def _filtrar(consulta, busqueda: str | None, id_empresa: int | None,
             activo: bool | None, correo_verificado: bool | None):
    if busqueda is not None:
        consulta = consulta.where(or_(Trabajador.nombres.contains(busqueda, autoescape=True),
                                      Trabajador.apellidos.contains(busqueda, autoescape=True),
                                      Trabajador.numero_documento.contains(busqueda, autoescape=True)))
    if id_empresa is not None:
        consulta = consulta.where(Trabajador.id_empresa == id_empresa)
    if activo is not None:
        consulta = consulta.where(Trabajador.activo == activo)
    if correo_verificado is not None:
        consulta = consulta.where(Trabajador.correo_verificado == correo_verificado)
    return consulta


def listar(db: Session, *, busqueda: str | None = None, id_empresa: int | None = None,
           activo: bool | None = None, correo_verificado: bool | None = None,
           offset: int = 0, limit: int = 10) -> list[Trabajador]:
    consulta = _filtrar(select(Trabajador), busqueda, id_empresa, activo, correo_verificado)
    consulta = consulta.order_by(Trabajador.apellidos, Trabajador.nombres, Trabajador.id_trabajador)
    return db.scalars(consulta.offset(offset).limit(limit)).all()


def contar(db: Session, *, busqueda: str | None = None, id_empresa: int | None = None,
           activo: bool | None = None, correo_verificado: bool | None = None) -> int:
    consulta = _filtrar(select(func.count()).select_from(Trabajador), busqueda, id_empresa, activo, correo_verificado)
    return db.scalar(consulta)


def registrar(db: Session, trabajador: Trabajador) -> Trabajador:
    db.add(trabajador)
    db.flush()
    return trabajador


def actualizar(db: Session, trabajador: Trabajador) -> Trabajador:
    db.flush()
    return trabajador
