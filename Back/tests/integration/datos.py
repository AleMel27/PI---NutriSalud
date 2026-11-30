from datetime import timedelta
from decimal import Decimal

from app.models.auditoria import Auditoria
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.notificacion_correo import NotificacionCorreo
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import (
    auditoria_repository, autorizacion_salto_vertical_repository, evaluacion_repository,
    evaluacion_imc_repository, evaluacion_salto_vertical_repository,
    notificacion_correo_repository, verificacion_correo_repository,
)


def evaluacion(db, datos, codigo="IMC", fecha=None):
    tipo = datos.catalogos.imc if codigo == "IMC" else datos.catalogos.salto
    return evaluacion_repository.registrar(db, Evaluacion(
        id_trabajador=datos.trabajador.id_trabajador, id_tipo_evaluacion=tipo,
        id_usuario_registro=datos.usuario.id_usuario, fecha_evaluacion=fecha or datos.fecha,
    ))


def detalle_imc(db, datos, cabecera):
    return evaluacion_imc_repository.registrar(db, EvaluacionIMC(
        id_evaluacion=cabecera.id_evaluacion, peso_kg=Decimal("70.00"), talla_m=Decimal("1.75"),
        imc=Decimal("22.86"), id_clasificacion=datos.catalogos.clases[0],
    ))


def autorizacion(db, datos, estado="AUTORIZADO", fecha=None):
    return autorizacion_salto_vertical_repository.registrar(db, AutorizacionSaltoVertical(
        id_trabajador=datos.trabajador.id_trabajador, id_medico=datos.usuario.id_usuario,
        estado=estado, observacion="Decisión sintética de prueba", fecha_decision=fecha or datos.fecha,
    ))


def detalle_salto(db, datos, cabecera, decision):
    return evaluacion_salto_vertical_repository.registrar(db, EvaluacionSaltoVertical(
        id_evaluacion=cabecera.id_evaluacion, id_autorizacion=decision.id_autorizacion,
        peso_kg=Decimal("70.00"), alcance_pie_cm=Decimal("200.0"), alcance_salto_cm=Decimal("250.0"),
        altura_salto_cm=Decimal("50.0"), potencia_pico_w=Decimal("4151.00"),
    ))


def verificacion(db, datos, fecha=None):
    inicio = fecha or datos.fecha
    return verificacion_correo_repository.registrar(db, VerificacionCorreo(
        id_trabajador=datos.trabajador.id_trabajador, correo_destino=datos.trabajador.correo,
        codigo_hash="a" * 64, fecha_creacion=inicio, fecha_expiracion=inicio + timedelta(minutes=10),
    ))


def auditoria(db, datos, cabecera):
    return auditoria_repository.registrar(db, Auditoria(
        id_usuario=datos.usuario.id_usuario, accion="REGISTRAR", entidad="evaluacion",
        id_entidad=cabecera.id_evaluacion, detalle={"origen": "prueba sintética"}, fecha=datos.fecha,
    ))


def notificacion(db, datos, cabecera):
    return notificacion_correo_repository.registrar(db, NotificacionCorreo(
        id_evaluacion=cabecera.id_evaluacion, correo_destino=datos.trabajador.correo,
        asunto="Prueba sin envío", tipo="RESULTADO",
    ))
