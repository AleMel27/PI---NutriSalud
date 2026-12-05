from datetime import timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import delete, event
from sqlalchemy.orm import Session, with_loader_criteria

from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.clasificacion_imc import ClasificacionIMC
from app.models.evaluacion import Evaluacion
from app.schemas.evaluacion_imc import EvaluacionIMCCreate, EvaluacionIMCUpdate
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalCreate, EvaluacionSaltoVerticalUpdate
from app.services import evaluacion_service, evaluacion_imc_service as imc, autorizacion_salto_vertical_service
from tests.calculos_datos import CATALOGO_IMC
from tests.integration.conftest import id_catalogo_libre
from tests.integration.rbac_datos import roles_rbac, crear_cuenta, limpiar_cuentas


@pytest.fixture
def entorno_evaluaciones(db, datos, roles_rbac, motor_pruebas, monkeypatch):
    cuentas = {nombre: crear_cuenta(db, rol, 'eva') for nombre, rol in roles_rbac.items()}
    cuentas['otro_evaluador'] = crear_cuenta(db, roles_rbac['EVALUADOR'], 'eva2')
    ids = {nombre: usuario.id_usuario for nombre, usuario in cuentas.items()}
    marca = uuid4().hex[:8]
    clases = []
    for nombre, minimo, maximo, orden in CATALOGO_IMC:
        fila = ClasificacionIMC(id_clasificacion=id_catalogo_libre(db, ClasificacionIMC),
            nombre=f'{nombre} {marca}', imc_minimo=Decimal(minimo), imc_maximo=Decimal(maximo), orden=orden)
        db.add(fila)
        clases.append(fila)
    db.flush()
    propias = [c.id_clasificacion for c in clases]
    libre = id_catalogo_libre(db, ClasificacionIMC)
    datos.trabajador.correo_verificado = True
    datos.trabajador.fecha_verificacion_correo = datos.fecha
    decision = AutorizacionSaltoVertical(id_trabajador=datos.trabajador.id_trabajador,
        id_medico=ids['MEDICO_OCUPACIONAL'], estado='AUTORIZADO', observacion='Decisión sintética reservada',
        fecha_decision=datos.fecha - timedelta(days=1), fecha_vencimiento=None)
    db.add(decision)
    db.flush()
    reloj = SimpleNamespace(ahora=datos.fecha + timedelta(hours=1))
    e = SimpleNamespace(actores=ids, trabajador=datos.trabajador.id_trabajador, empresa=datos.empresa.id_empresa,
        correo=datos.trabajador.correo, fecha=datos.fecha, decision=decision.id_autorizacion,
        clases=propias, libre_clase=libre, marca=marca, reloj=reloj,
        tipo_imc=datos.catalogos.imc, tipo_salto=datos.catalogos.salto)
    db.commit()
    def ahora():
        return reloj.ahora.replace(tzinfo=timezone(timedelta(hours=-5)))
    monkeypatch.setattr(evaluacion_service, 'ahora_peru', ahora)
    monkeypatch.setattr(autorizacion_salto_vertical_service, 'ahora_peru', ahora)

    def aislar(operacion):
        claves = operacion.session.info.get('clases_evaluacion')
        if operacion.is_select and claves is not None and operacion.session.get_bind() is motor_pruebas:
            operacion.statement = operacion.statement.options(with_loader_criteria(
                ClasificacionIMC, ClasificacionIMC.id_clasificacion.in_(claves),
            ))
    db.info['clases_evaluacion'] = propias
    event.listen(Session, 'do_orm_execute', aislar)
    try:
        yield e
    finally:
        event.remove(Session, 'do_orm_execute', aislar)
        db.info.pop('clases_evaluacion', None)
        db.rollback()
        with Session(motor_pruebas) as limpieza:
            limpieza.execute(delete(Evaluacion).where(Evaluacion.id_trabajador == e.trabajador))
            limpieza.execute(delete(AutorizacionSaltoVertical).where(AutorizacionSaltoVertical.id_trabajador == e.trabajador))
            limpieza.execute(delete(ClasificacionIMC).where(ClasificacionIMC.id_clasificacion.in_(propias)))
            limpieza.commit()
        limpiar_cuentas(motor_pruebas, list(ids.values()))


def entrada_evaluacion(e, modulo, **cambios):
    datos = dict(id_trabajador=e.trabajador, fecha_evaluacion=e.fecha, peso_kg='75.00', observaciones='Nota clínica reservada')
    datos.update(dict(talla_m='1.75') if modulo is imc else dict(alcance_pie_cm='220.0', alcance_salto_cm='260.0'))
    datos.update(cambios)
    return (EvaluacionIMCCreate if modulo is imc else EvaluacionSaltoVerticalCreate)(**datos)


def correccion_evaluacion(modulo, **cambios):
    return (EvaluacionIMCUpdate if modulo is imc else EvaluacionSaltoVerticalUpdate)(motivo_correccion='Error de transcripción', **cambios)
