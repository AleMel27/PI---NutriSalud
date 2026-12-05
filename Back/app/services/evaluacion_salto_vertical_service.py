from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import TipoEvaluacionCodigo, EstadoAutorizacionSaltoVertical
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.usuario import Usuario
from app.repositories import trabajador_repository, autorizacion_salto_vertical_repository
from app.repositories import evaluacion_salto_vertical_repository as repository
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalCreate, EvaluacionSaltoVerticalUpdate, EvaluacionSaltoVerticalResponse
from app.services import notificacion_correo_service
from app.services import evaluacion_service as comun, autorizacion_salto_vertical_service
from app.utils.calculos import calcular_altura_salto, calcular_potencia


def _respuesta(detalle: EvaluacionSaltoVertical, cabecera: Evaluacion, actor: Usuario) -> EvaluacionSaltoVerticalResponse:
    return EvaluacionSaltoVerticalResponse(
        id_evaluacion=detalle.id_evaluacion, evaluacion=comun._respuesta_cabecera(cabecera, actor),
        id_autorizacion=detalle.id_autorizacion, peso_kg=detalle.peso_kg,
        alcance_pie_cm=detalle.alcance_pie_cm, alcance_salto_cm=detalle.alcance_salto_cm,
        altura_salto_cm=detalle.altura_salto_cm, potencia_pico_w=detalle.potencia_pico_w,
    )


def _valores(detalle: EvaluacionSaltoVertical) -> dict:
    return dict(peso_kg=detalle.peso_kg, alcance_pie_cm=detalle.alcance_pie_cm,
        alcance_salto_cm=detalle.alcance_salto_cm, altura_salto_cm=detalle.altura_salto_cm,
        potencia_pico_w=detalle.potencia_pico_w, fecha_evaluacion=detalle.evaluacion.fecha_evaluacion,
        observaciones=detalle.evaluacion.observaciones)


def registrar(db: Session, datos: EvaluacionSaltoVerticalCreate, *, actor: Usuario) -> EvaluacionSaltoVerticalResponse:
    try:
        autorizacion = autorizacion_salto_vertical_service.exigir_vigente(db, datos.id_trabajador, datos.fecha_evaluacion, actor=actor)
        # El helper ya coordina actor/empresa/trabajador; su interfaz solo devuelve autorización.
        trabajador = trabajador_repository.buscar_por_id(db, datos.id_trabajador, bloquear=True)
        comun._validar_registro(trabajador, datos.fecha_evaluacion)
        tipo = comun.resolver_tipo(db, TipoEvaluacionCodigo.SALTO_VERTICAL)
        altura = calcular_altura_salto(datos.alcance_pie_cm, datos.alcance_salto_cm)
        potencia = calcular_potencia(datos.peso_kg, altura)
        cabecera = comun.repository.registrar(db, Evaluacion(id_trabajador=trabajador.id_trabajador,
            id_tipo_evaluacion=tipo.id_tipo_evaluacion, id_usuario_registro=actor.id_usuario,
            fecha_evaluacion=datos.fecha_evaluacion, observaciones=datos.observaciones))
        detalle = repository.registrar(db, EvaluacionSaltoVertical(id_evaluacion=cabecera.id_evaluacion,
            id_autorizacion=autorizacion.id_autorizacion, peso_kg=datos.peso_kg,
            alcance_pie_cm=datos.alcance_pie_cm, alcance_salto_cm=datos.alcance_salto_cm,
            altura_salto_cm=altura, potencia_pico_w=potencia))
        comun._eventos(db, cabecera, trabajador, actor)
        respuesta = _respuesta(detalle, cabecera, actor)
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise


def buscar_por_id(db: Session, id_evaluacion: int, *, actor: Usuario) -> EvaluacionSaltoVerticalResponse:
    try:
        actor = comun.autorizar_actor(db, actor, *comun.ROLES_CLINICOS)
        detalle = repository.buscar_por_evaluacion(db, id_evaluacion,
            incluir_observaciones=actor.rol.nombre == comun.RolNombre.MEDICO_OCUPACIONAL)
        if detalle is None:
            raise AppError(404, 'La evaluación no fue encontrada', 'EVALUACION_NO_ENCONTRADA')
        comun._propiedad(detalle.evaluacion, actor)
        respuesta = _respuesta(detalle, detalle.evaluacion, actor)
        db.rollback()
        return respuesta
    except Exception:
        db.rollback()
        raise


def corregir(db: Session, id_evaluacion: int, datos: EvaluacionSaltoVerticalUpdate, *, actor: Usuario) -> EvaluacionSaltoVerticalResponse:
    try:
        actor = comun.autorizar_actor(db, actor, *comun.ROLES_CLINICOS)
        inicial = comun._obtener(db, id_evaluacion)
        comun._propiedad(inicial, actor, corregir=True)
        trabajador = comun._bloquear_trabajador(db, inicial.id_trabajador)
        aplicable = None
        if 'fecha_evaluacion' in datos.model_fields_set:
            aplicable = autorizacion_salto_vertical_repository.obtener_ultima(db, trabajador.id_trabajador,
                hasta=datos.fecha_evaluacion, bloquear=True, incluir_observacion=False)
        cabecera = comun._obtener(db, id_evaluacion, bloquear=True)
        comun._propiedad(cabecera, actor, corregir=True)
        detalle = repository.buscar_por_evaluacion(db, id_evaluacion, bloquear=True)
        tipo = comun.resolver_tipo(db, TipoEvaluacionCodigo.SALTO_VERTICAL)
        if detalle is None or cabecera.id_tipo_evaluacion != tipo.id_tipo_evaluacion or cabecera.id_trabajador != trabajador.id_trabajador:
            raise AppError(404, 'La evaluación no fue encontrada', 'EVALUACION_NO_ENCONTRADA')
        antes = _valores(detalle)
        cambios = datos.model_dump(exclude_unset=True)
        cambios.pop('motivo_correccion')
        if not any(valor != antes[campo] for campo, valor in cambios.items()):
            raise AppError(400, 'No se detectaron cambios en la evaluación', 'EVALUACION_SIN_CAMBIOS')
        tipo_notificacion, canceladas = notificacion_correo_service.preparar_correccion(db, id_evaluacion)
        try:
            completo = EvaluacionSaltoVerticalCreate(id_trabajador=cabecera.id_trabajador,
                fecha_evaluacion=cambios.get('fecha_evaluacion', cabecera.fecha_evaluacion),
                observaciones=cambios.get('observaciones', cabecera.observaciones),
                peso_kg=cambios.get('peso_kg', detalle.peso_kg),
                alcance_pie_cm=cambios.get('alcance_pie_cm', detalle.alcance_pie_cm),
                alcance_salto_cm=cambios.get('alcance_salto_cm', detalle.alcance_salto_cm))
        except ValidationError:
            raise AppError(422, 'Los datos de la solicitud no son válidos', 'ERROR_VALIDACION') from None
        comun._validar_registro(trabajador, completo.fecha_evaluacion)
        if completo.fecha_evaluacion != cabecera.fecha_evaluacion:
            if aplicable is None or aplicable.id_autorizacion != detalle.id_autorizacion or aplicable.estado != EstadoAutorizacionSaltoVertical.AUTORIZADO:
                raise AppError(409, 'No existe una autorización médica vigente para realizar el salto', 'AUTORIZACION_NO_VIGENTE')
            if aplicable.fecha_vencimiento is not None and completo.fecha_evaluacion >= aplicable.fecha_vencimiento:
                raise AppError(409, 'La autorización médica ha vencido', 'AUTORIZACION_VENCIDA')
        altura = calcular_altura_salto(completo.alcance_pie_cm, completo.alcance_salto_cm)
        potencia = calcular_potencia(completo.peso_kg, altura)
        comun.repository.actualizar(db, cabecera, fecha_evaluacion=completo.fecha_evaluacion, observaciones=completo.observaciones)
        repository.actualizar(db, detalle, peso_kg=completo.peso_kg, alcance_pie_cm=completo.alcance_pie_cm,
            alcance_salto_cm=completo.alcance_salto_cm, altura_salto_cm=altura, potencia_pico_w=potencia)
        comun._eventos(db, cabecera, trabajador, actor,
            correccion=comun._cambios_auditables(antes, _valores(detalle), datos.motivo_correccion),
            tipo_notificacion=tipo_notificacion, canceladas=canceladas)
        respuesta = _respuesta(detalle, cabecera, actor)
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise
