from fastapi import APIRouter

from app.routers._common import Db, RegistroTrabajador
from app.schemas.respuestas import RespuestaExitosa
from app.schemas.verificacion_correo import (VerificacionCorreoSolicitud, VerificacionCorreoReenvio,
    VerificacionCorreoConfirmacion, VerificacionCorreoResponse)
from app.services import verificacion_correo_service as service
from app.utils.respuestas import respuesta_exitosa

router = APIRouter(prefix='/verificaciones-correo', tags=['Verificación de correo'])


@router.post('/solicitar', status_code=201, response_model=RespuestaExitosa[VerificacionCorreoResponse])
def solicitar(datos: VerificacionCorreoSolicitud, db: Db, actor: RegistroTrabajador):
    return respuesta_exitosa('Código solicitado', service.solicitar(db, datos, actor=actor))


@router.post('/reenviar', status_code=201, response_model=RespuestaExitosa[VerificacionCorreoResponse])
def reenviar(datos: VerificacionCorreoReenvio, db: Db, actor: RegistroTrabajador):
    return respuesta_exitosa('Código reenviado', service.reenviar(db, datos, actor=actor))


@router.post('/confirmar', response_model=RespuestaExitosa[VerificacionCorreoResponse])
def confirmar(datos: VerificacionCorreoConfirmacion, db: Db, actor: RegistroTrabajador):
    return respuesta_exitosa('Correo verificado', service.confirmar(db, datos, actor=actor))
