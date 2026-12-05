from sqlalchemy import func, select
from sqlalchemy.orm import Session, contains_eager, defer, joinedload

from app.models.usuario import Usuario


def buscar_por_id(db: Session, id_usuario: int, *, bloquear: bool = False) -> Usuario | None:
    if bloquear:
        return db.get(Usuario, id_usuario, with_for_update=True, populate_existing=True,
                      options=[defer(Usuario.password_hash)])
    return db.get(Usuario, id_usuario)


def buscar_para_autenticacion(db: Session, id_usuario: int) -> Usuario | None:
    consulta = select(Usuario).where(Usuario.id_usuario == id_usuario)
    consulta = consulta.options(joinedload(Usuario.rol), defer(Usuario.password_hash))
    return db.scalar(consulta.execution_options(populate_existing=True))


def buscar_para_autorizacion(db: Session, id_usuario: int) -> Usuario | None:
    consulta = select(Usuario).join(Usuario.rol).where(Usuario.id_usuario == id_usuario)
    consulta = consulta.options(contains_eager(Usuario.rol), defer(Usuario.password_hash))
    consulta = consulta.with_for_update(of=Usuario).execution_options(populate_existing=True)
    return db.scalar(consulta)


def buscar_otro_administrador_activo(db: Session, id_rol: int, id_excluido: int) -> int | None:
    consulta = select(Usuario.id_usuario).where(
        Usuario.id_rol == id_rol, Usuario.activo == 1, Usuario.id_usuario != id_excluido,
    )
    return db.scalar(consulta.order_by(Usuario.id_usuario).limit(1).with_for_update())


def buscar_por_nombre_usuario(db: Session, nombre_usuario: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(Usuario.nombre_usuario == nombre_usuario))


def buscar_por_correo(db: Session, correo: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(Usuario.correo == correo))


def _filtrar(consulta, id_rol: int | None, activo: bool | None):
    if id_rol is not None:
        consulta = consulta.where(Usuario.id_rol == id_rol)
    if activo is not None:
        consulta = consulta.where(Usuario.activo == activo)
    return consulta


def listar(db: Session, *, id_rol: int | None = None, activo: bool | None = None,
           offset: int = 0, limit: int = 10) -> list[Usuario]:
    consulta = _filtrar(select(Usuario), id_rol, activo)
    consulta = consulta.options(defer(Usuario.password_hash))
    return db.scalars(consulta.order_by(Usuario.id_usuario).offset(offset).limit(limit)).all()


def contar(db: Session, *, id_rol: int | None = None, activo: bool | None = None) -> int:
    consulta = _filtrar(select(func.count()).select_from(Usuario), id_rol, activo)
    return db.scalar(consulta)


def registrar(db: Session, usuario: Usuario) -> Usuario:
    db.add(usuario)
    db.flush()
    return usuario


def actualizar(db: Session, usuario: Usuario) -> Usuario:
    db.flush()
    return usuario
