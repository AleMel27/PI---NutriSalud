from pydantic import ValidationError
from sqlalchemy.exc import MultipleResultsFound
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.enums import TipoEvaluacionCodigo
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.usuario import Usuario
from app.repositories import clasificacion_imc_repository
from app.repositories import evaluacion_imc_repository as repository
from app.schemas.evaluacion_imc import EvaluacionIMCCreate, EvaluacionIMCUpdate, EvaluacionIMCResponse
from app.services import notificacion_correo_service
from app.services import evaluacion_service as comun
from app.utils.calculos import calcular_imc


def _clasificar(db: Session, imc):
    try:
        clasificacion = clasificacion_imc_repository.buscar_por_imc(db, imc)
    except MultipleResultsFound:
        clasificacion = None
    if clasificacion is None:
        raise AppError(409, 'No existe una clasificación IMC aplicable al resultado', 'CLASIFICACION_NO_DISPONIBLE')
    return clasificacion


def _respuesta(detalle: EvaluacionIMC, cabecera: Evaluacion, actor: Usuario) -> EvaluacionIMCResponse:
    return EvaluacionIMCResponse(
        id_evaluacion=detalle.id_evaluacion, evaluacion=comun._respuesta_cabecera(cabecera, actor),
        peso_kg=detalle.peso_kg, talla_m=detalle.talla_m, imc=detalle.imc,
        id_clasificacion=detalle.id_clasificacion, clasificacion=detalle.clasificacion,
    )


def _valores(detalle: EvaluacionIMC) -> dict:
    return dict(peso_kg=detalle.peso_kg, talla_m=detalle.talla_m, imc=detalle.imc,
        id_clasificacion=detalle.id_clasificacion, fecha_evaluacion=detalle.evaluacion.fecha_evaluacion,
        observaciones=detalle.evaluacion.observaciones)


def registrar(db: Session, datos: EvaluacionIMCCreate, *, actor: Usuario) -> EvaluacionIMCResponse:
    try:
        actor = comun.autorizar_actor(db, actor, *comun.ROLES_CLINICOS)
        trabajador = comun._bloquear_trabajador(db, datos.id_trabajador)
        comun._validar_registro(trabajador, datos.fecha_evaluacion)
        tipo = comun.resolver_tipo(db, TipoEvaluacionCodigo.IMC)
        imc = calcular_imc(datos.peso_kg, datos.talla_m)
        clase = _clasificar(db, imc)
        cabecera = comun.repository.registrar(db, Evaluacion(id_trabajador=trabajador.id_trabajador,
            id_tipo_evaluacion=tipo.id_tipo_evaluacion, id_usuario_registro=actor.id_usuario,
            fecha_evaluacion=datos.fecha_evaluacion, observaciones=datos.observaciones))
        detalle = repository.registrar(db, EvaluacionIMC(id_evaluacion=cabecera.id_evaluacion,
            peso_kg=datos.peso_kg, talla_m=datos.talla_m,
            imc=imc, id_clasificacion=clase.id_clasificacion, clasificacion=clase))
        comun._eventos(db, cabecera, trabajador, actor)
        respuesta = _respuesta(detalle, cabecera, actor)
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise


def buscar_por_id(db: Session, id_evaluacion: int, *, actor: Usuario) -> EvaluacionIMCResponse:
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


def corregir(db: Session, id_evaluacion: int, datos: EvaluacionIMCUpdate, *, actor: Usuario) -> EvaluacionIMCResponse:
    try:
        actor = comun.autorizar_actor(db, actor, *comun.ROLES_CLINICOS)
        inicial = comun._obtener(db, id_evaluacion)
        comun._propiedad(inicial, actor, corregir=True)
        trabajador = comun._bloquear_trabajador(db, inicial.id_trabajador)
        cabecera = comun._obtener(db, id_evaluacion, bloquear=True)
        comun._propiedad(cabecera, actor, corregir=True)
        detalle = repository.buscar_por_evaluacion(db, id_evaluacion, bloquear=True)
        tipo = comun.resolver_tipo(db, TipoEvaluacionCodigo.IMC)
        if detalle is None or cabecera.id_tipo_evaluacion != tipo.id_tipo_evaluacion or cabecera.id_trabajador != trabajador.id_trabajador:
            raise AppError(404, 'La evaluación no fue encontrada', 'EVALUACION_NO_ENCONTRADA')
        antes = _valores(detalle)
        cambios = datos.model_dump(exclude_unset=True)
        cambios.pop('motivo_correccion')
        if not any(valor != antes[campo] for campo, valor in cambios.items()):
            raise AppError(400, 'No se detectaron cambios en la evaluación', 'EVALUACION_SIN_CAMBIOS')
        tipo_notificacion, canceladas = notificacion_correo_service.preparar_correccion(db, id_evaluacion)
        try:
            completo = EvaluacionIMCCreate(id_trabajador=cabecera.id_trabajador,
                fecha_evaluacion=cambios.get('fecha_evaluacion', cabecera.fecha_evaluacion),
                observaciones=cambios.get('observaciones', cabecera.observaciones),
                peso_kg=cambios.get('peso_kg', detalle.peso_kg), talla_m=cambios.get('talla_m', detalle.talla_m))
        except ValidationError:
            raise AppError(422, 'Los datos de la solicitud no son válidos', 'ERROR_VALIDACION') from None
        comun._validar_registro(trabajador, completo.fecha_evaluacion)
        imc = calcular_imc(completo.peso_kg, completo.talla_m)
        clase = _clasificar(db, imc)
        comun.repository.actualizar(db, cabecera, fecha_evaluacion=completo.fecha_evaluacion, observaciones=completo.observaciones)
        repository.actualizar(db, detalle, peso_kg=completo.peso_kg, talla_m=completo.talla_m, imc=imc, clasificacion=clase)
        comun._eventos(db, cabecera, trabajador, actor,
            correccion=comun._cambios_auditables(antes, _valores(detalle), datos.motivo_correccion),
            tipo_notificacion=tipo_notificacion, canceladas=canceladas)
        respuesta = _respuesta(detalle, cabecera, actor)
        db.commit()
        return respuesta
    except Exception:
        db.rollback()
        raise
