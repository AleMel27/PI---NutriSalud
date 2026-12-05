from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.enums import RolNombre
from app.models.rol import Rol
from app.models.usuario import Usuario
from app.repositories import rol_repository
from tests.integration.conftest import id_catalogo_libre


@pytest.fixture
def roles_rbac(db, motor_pruebas):
    roles = {}
    nuevos = []
    for nombre in RolNombre:
        rol = rol_repository.buscar_por_nombre(db, nombre)
        if rol is None:
            rol = Rol(id_rol=id_catalogo_libre(db, Rol), nombre=nombre, descripcion="Catálogo de prueba RBAC")
            db.add(rol)
            db.flush()
            nuevos.append(rol.id_rol)
        roles[nombre] = rol
    yield roles
    db.rollback()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as limpieza:
        for identificador in nuevos:
            if limpieza.scalar(select(func.count()).select_from(Usuario).where(Usuario.id_rol == identificador)) == 0:
                limpieza.execute(delete(Rol).where(Rol.id_rol == identificador))
        limpieza.commit()


def crear_cuenta(db, rol, sufijo="rbac"):
    marca = uuid4().hex[:16]
    usuario = Usuario(id_rol=rol.id_rol, nombres="Cuenta sintética", apellidos="Prueba RBAC",
                      nombre_usuario=f"{sufijo}-{marca}", correo=f"{sufijo}-{marca}@example.com",
                      password_hash="hash-ficticio", activo=True)
    db.add(usuario)
    db.flush()
    return usuario


def limpiar_cuentas(motor, identificadores):
    with Session(motor, autoflush=False, expire_on_commit=True) as limpieza:
        limpieza.execute(delete(Usuario).where(Usuario.id_usuario.in_(identificadores)))
        limpieza.commit()


@pytest.fixture
def actor_admin(db, roles_rbac, motor_pruebas):
    actor = crear_cuenta(db, roles_rbac[RolNombre.ADMINISTRADOR], "admin")
    identificador = actor.id_usuario
    yield actor
    db.rollback()
    limpiar_cuentas(motor_pruebas, [identificador])
