import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models.auditoria import Auditoria
from app.models.empresa import Empresa
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.notificacion_correo import NotificacionCorreo
from tests.integration.datos import auditoria, detalle_imc, evaluacion, notificacion


def test_flush_no_confirma_y_rollback_revierte(db, datos, motor_pruebas):
    id_empresa = datos.empresa.id_empresa
    assert id_empresa is not None and db.in_transaction()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as observador:
        assert observador.get(Empresa, id_empresa) is None
    db.rollback()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as observador:
        assert observador.get(Empresa, id_empresa) is None


def test_commit_real_expira_y_publica(db, datos, motor_pruebas):
    id_empresa = datos.empresa.id_empresa
    db.commit()
    assert "razon_social" in inspect(datos.empresa).expired_attributes
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as observador:
        assert observador.get(Empresa, id_empresa) is not None


@pytest.mark.parametrize("fallar", [False, True])
def test_unidad_atomica_evaluacion_detalle_auditoria_notificacion(db, datos, motor_pruebas, fallar):
    cabecera = evaluacion(db, datos)
    id_evaluacion = cabecera.id_evaluacion
    detalle_imc(db, datos, cabecera)
    auditoria(db, datos, cabecera)
    correo = notificacion(db, datos, cabecera)
    if fallar:
        correo.estado = "ENVIADO"  # Falta fecha_envio: falla el CHECK real.
        with pytest.raises(OperationalError) as error:
            db.flush()
        assert error.value.orig.args[0] == 3819
        db.rollback()
    else:
        db.commit()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as observador:
        entidades = [
            observador.get(Evaluacion, id_evaluacion),
            observador.get(EvaluacionIMC, id_evaluacion),
            observador.scalar(select(Auditoria).where(Auditoria.entidad == "evaluacion", Auditoria.id_entidad == id_evaluacion)),
            observador.scalar(select(NotificacionCorreo).where(NotificacionCorreo.id_evaluacion == id_evaluacion)),
        ]
        if fallar:
            assert all(entidad is None for entidad in entidades)
        else:
            assert all(entidad is not None for entidad in entidades)
