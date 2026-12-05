from datetime import date
from uuid import uuid4

import pytest

from app.models.enums import RolNombre
from app.schemas.empresa import EmpresaCreate
from app.schemas.trabajador import TrabajadorCreate
from tests.integration.rbac_datos import crear_cuenta, limpiar_cuentas, roles_rbac


@pytest.fixture
def actores_et(db, roles_rbac, motor_pruebas):
    cuentas = {nombre: crear_cuenta(db, rol, "et") for nombre, rol in roles_rbac.items()}
    cuentas["otro_admin"] = crear_cuenta(db, roles_rbac[RolNombre.ADMINISTRADOR], "et2")
    ids = {nombre: cuenta.id_usuario for nombre, cuenta in cuentas.items()}
    db.commit()
    try:
        yield ids
    finally:
        db.rollback()
        limpiar_cuentas(motor_pruebas, list(ids.values()))


def entrada_empresa(**cambios):
    valores = dict(ruc=str(uuid4().int % 10**11).zfill(11), razon_social=f"Sintética {uuid4().hex[:12]} 50%_/",
                   telefono="555", nombre_contacto="Contacto sintético")
    valores.update(cambios)
    return EmpresaCreate(**valores)


def entrada_trabajador(id_empresa, **cambios):
    valores = dict(id_empresa=id_empresa, tipo_documento="PASAPORTE", numero_documento=uuid4().hex[:15],
                   nombres="Persona sintética", apellidos="Prueba", fecha_nacimiento=date(1990, 1, 1),
                   sexo="F", correo="ficticio@example.com")
    valores.update(cambios)
    return TrabajadorCreate(**valores)
