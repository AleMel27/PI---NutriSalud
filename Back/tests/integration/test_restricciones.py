from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, SAWarning

from app.models.empresa import Empresa
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.usuario import Usuario
from tests.integration.datos import autorizacion, detalle_imc, detalle_salto, evaluacion, notificacion, verificacion


@pytest.mark.parametrize("restriccion", ["ruc", "username", "correo", "documento"])
def test_unique_reales(db, datos, restriccion):
    if restriccion == "ruc":
        duplicado = Empresa(ruc=datos.empresa.ruc, razon_social="Duplicado sintético")
    elif restriccion in {"username", "correo"}:
        duplicado = Usuario(id_rol=datos.catalogos.rol, nombres="Duplicado", apellidos="Sintético",
                            correo=f"otro-{datos.marca}@example.com", nombre_usuario=f"otro-{datos.marca}", password_hash="hash-ficticio")
        if restriccion == "username":
            duplicado.nombre_usuario = datos.usuario.nombre_usuario
        else:
            duplicado.correo = datos.usuario.correo
    else:
        from app.models.trabajador import Trabajador
        duplicado = Trabajador(id_empresa=datos.empresa.id_empresa, tipo_documento=datos.trabajador.tipo_documento,
                                numero_documento=datos.trabajador.numero_documento, nombres="Duplicado", apellidos="Prueba",
                                fecha_nacimiento=datos.trabajador.fecha_nacimiento, sexo="F", correo="duplicado@example.com")
    with pytest.raises(IntegrityError) as error:
        db.add(duplicado)
        db.flush()
    assert error.value.orig.args[0] == 1062
    db.rollback()


@pytest.mark.parametrize("restriccion,codigo", [("not_null", 1048), ("fk", 1452), ("enum", 1265)])
def test_not_null_fk_y_enum_servidor(db, datos, restriccion, codigo):
    if restriccion == "not_null":
        datos.usuario.nombres = None
    elif restriccion == "fk":
        datos.trabajador.id_empresa = db.scalar(select(func.max(Empresa.id_empresa))) + 1
    else:
        # Sexo no valida strings en el ORM: el rechazo procede realmente de MySQL.
        datos.trabajador.sexo = "INVALIDO"
    with pytest.raises((IntegrityError, DataError)) as error:
        db.flush()
    assert error.value.orig.args[0] == codigo
    db.rollback()


def test_clave_primaria(db, datos):
    cabecera = evaluacion(db, datos)
    original = detalle_imc(db, datos, cabecera)
    duplicado = EvaluacionIMC(id_evaluacion=cabecera.id_evaluacion, peso_kg=70, talla_m=1.75,
                             imc=22.86, id_clasificacion=datos.catalogos.clases[0])
    with pytest.warns(SAWarning, match="conflicts with persistent instance"):
        with pytest.raises(IntegrityError) as error:
            db.add(duplicado)
            db.flush()
    assert error.value.orig.args[0] == 1062
    db.rollback()
    assert original is not duplicado


@pytest.mark.parametrize("caso", [
    "ruc", "correo_trabajador", "peso_imc", "talla_imc", "expiracion",
    "fecha_verificacion", "verificacion_fuera_de_plazo", "rango_clasificacion", "observacion_medica", "vencimiento_medico",
    "peso_salto", "alcances", "altura", "fecha_notificacion",
])
def test_checks_reales(db, datos, caso):
    if caso == "ruc":
        datos.empresa.ruc = "abcdefghijk"
    elif caso == "correo_trabajador":
        datos.trabajador.correo_verificado = 1
    elif caso in {"peso_imc", "talla_imc"}:
        detalle = detalle_imc(db, datos, evaluacion(db, datos))
        if caso == "peso_imc":
            detalle.peso_kg = Decimal("19.00")
        else:
            detalle.talla_m = Decimal("0.99")
    elif caso in {"expiracion", "fecha_verificacion", "verificacion_fuera_de_plazo"}:
        solicitud = verificacion(db, datos)
        if caso == "expiracion":
            solicitud.fecha_expiracion = solicitud.fecha_creacion
        else:
            solicitud.estado = "VERIFICADO"
            if caso == "verificacion_fuera_de_plazo":
                solicitud.fecha_verificacion = solicitud.fecha_expiracion
    elif caso == "rango_clasificacion":
        from app.models.clasificacion_imc import ClasificacionIMC
        clase = db.get(ClasificacionIMC, datos.catalogos.clases[0])
        clase.imc_minimo = clase.imc_maximo
    elif caso in {"observacion_medica", "vencimiento_medico"}:
        decision = autorizacion(db, datos)
        if caso == "observacion_medica":
            decision.observacion = "   "
        else:
            decision.fecha_vencimiento = decision.fecha_decision
    elif caso in {"peso_salto", "alcances", "altura"}:
        detalle = detalle_salto(db, datos, evaluacion(db, datos, "SALTO_VERTICAL"), autorizacion(db, datos))
        if caso == "peso_salto":
            detalle.peso_kg = Decimal("301.00")
        elif caso == "alcances":
            detalle.alcance_salto_cm = detalle.alcance_pie_cm
        else:
            detalle.alcance_salto_cm = Decimal("351.0")
    else:
        correo = notificacion(db, datos, evaluacion(db, datos))
        correo.estado = "ENVIADO"
    with pytest.raises(OperationalError) as error:
        db.flush()
    assert error.value.orig.args[0] == 3819
    db.rollback()


@pytest.mark.parametrize("caso", ["decimal", "unsigned"])
def test_limites_fisicos_en_modo_estricto(db, datos, caso):
    if caso == "decimal":
        detalle = detalle_imc(db, datos, evaluacion(db, datos))
        detalle.imc = Decimal("1000.00")
    else:
        solicitud = verificacion(db, datos)
        solicitud.intentos = 256
    with pytest.raises(DataError) as error:
        db.flush()
    assert error.value.orig.args[0] == 1264
    db.rollback()


def test_on_delete_cascade(db, datos):
    cabecera = evaluacion(db, datos)
    detalle_imc(db, datos, cabecera)
    correo = notificacion(db, datos, cabecera)
    id_evaluacion, id_notificacion = cabecera.id_evaluacion, correo.id_notificacion
    db.delete(cabecera)
    db.flush()
    db.expire_all()
    assert db.get(EvaluacionIMC, id_evaluacion) is None
    from app.models.notificacion_correo import NotificacionCorreo
    assert db.get(NotificacionCorreo, id_notificacion) is None



def test_on_delete_restrict(db, datos):
    db.delete(datos.empresa)
    with pytest.raises(IntegrityError) as error:
        db.flush()
    assert error.value.orig.args[0] == 1451
    db.rollback()


def test_on_delete_set_null(db, datos):
    from app.models.auditoria import Auditoria
    registro = Auditoria(id_usuario=datos.usuario.id_usuario, accion="PRUEBA", detalle={"origen": "sintético"})
    db.add(registro)
    db.flush()
    identificador = registro.id_auditoria
    db.delete(datos.usuario)
    db.flush()
    db.expire_all()
    assert db.get(Auditoria, identificador).id_usuario is None
