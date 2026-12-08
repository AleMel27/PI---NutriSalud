from datetime import timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.enums import RolNombre
from app.schemas import autorizacion_salto_vertical as schemas
from app.services import autorizacion_salto_vertical_service as servicio
from tests.integration.rbac_datos import crear_cuenta, limpiar_cuentas, roles_rbac


@pytest.fixture
def entorno_medico(db, datos, roles_rbac, motor_pruebas, monkeypatch):
    cuentas = {nombre: crear_cuenta(db, rol, 'med') for nombre, rol in roles_rbac.items()}
    cuentas['otro_medico'] = crear_cuenta(db, roles_rbac[RolNombre.MEDICO_OCUPACIONAL], 'med2')
    cuentas['otro_admin'] = crear_cuenta(db, roles_rbac[RolNombre.ADMINISTRADOR], 'medadm')
    ids = {nombre: cuenta.id_usuario for nombre, cuenta in cuentas.items()}
    reloj = SimpleNamespace(ahora=datos.fecha)
    def ahora():
        return reloj.ahora.replace(tzinfo=timezone(timedelta(hours=-5)))
    monkeypatch.setattr(servicio, 'ahora_peru', ahora)
    monkeypatch.setattr(schemas, 'ahora_peru', ahora)
    entorno = SimpleNamespace(actores=ids, trabajador=datos.trabajador.id_trabajador,
        empresa=datos.empresa.id_empresa, reloj=reloj)
    db.commit()
    try:
        yield entorno
    finally:
        db.rollback()
        # Solo decisiones de médicos sintéticos propios; evita la FK RESTRICT al limpiar cuentas.
        with Session(motor_pruebas) as limpieza:
            limpieza.execute(delete(AutorizacionSaltoVertical).where(AutorizacionSaltoVertical.id_medico.in_(ids.values())))
            limpieza.commit()
        limpiar_cuentas(motor_pruebas, list(ids.values()))


def entrada_medica(entorno, *, estado='AUTORIZADO', vencimiento=None):
    if estado == 'AUTORIZADO' and vencimiento is None:
        vencimiento = entorno.reloj.ahora + timedelta(days=30)
    return schemas.AutorizacionSaltoVerticalCreate(id_trabajador=entorno.trabajador,
        estado=estado, observacion='Observación médica sintética confidencial', fecha_vencimiento=vencimiento)


def sembrar_decision(db, entorno, *, fecha=None, estado='AUTORIZADO', vencimiento=None):
    decision = AutorizacionSaltoVertical(id_trabajador=entorno.trabajador,
        id_medico=entorno.actores[RolNombre.MEDICO_OCUPACIONAL], estado=estado,
        observacion='Observación médica sintética confidencial',
        fecha_decision=fecha or entorno.reloj.ahora, fecha_vencimiento=vencimiento)
    db.add(decision)
    db.flush()
    return decision
