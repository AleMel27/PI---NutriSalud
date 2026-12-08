import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.utils import is_body_allowed_for_status_code
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app.core.config import get_settings
from app.core.database import check_database_connection, dispose_engine
from app.core.exceptions import AppError
from app.utils.respuestas import respuesta_error, respuesta_exitosa
from app.routers import (auth_router, usuario_router, rol_router, empresa_router, trabajador_router,
    verificacion_correo_router, autorizacion_salto_vertical_router, evaluacion_router,
    evaluacion_imc_router, evaluacion_salto_vertical_router, auditoria_router,
    notificacion_correo_router, catalogo_router, dashboard_router, reporte_router)
from app.schemas.respuestas import RespuestaError

settings = get_settings()
logger = logging.getLogger("uvicorn.error")


# Uvicorn vuelve a registrar errores 500 con traza; conservar solo el registro seguro.
def sin_trazas(record):
    return not record.exc_info


logger.addFilter(sin_trazas)


@asynccontextmanager
async def lifespan(application: FastAPI):
    logger.setLevel(settings.LOG_LEVEL)
    logger.info("Inicio de NutriSalud API")
    try:
        yield
    finally:
        await run_in_threadpool(dispose_engine)
        logger.info("Cierre de NutriSalud API")


api = FastAPI(
    title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan, debug=False,
    description="API de evaluaciones ocupacionales y nutricionales de NutriSalud.",
)


HTTP_ERRORS = {
    400: ("La solicitud no es válida", "SOLICITUD_INVALIDA"),
    401: ("Se requiere autenticación", "NO_AUTENTICADO"),
    403: ("No tiene permisos para realizar esta operación", "ACCESO_DENEGADO"),
    404: ("El recurso solicitado no fue encontrado", "RECURSO_NO_ENCONTRADO"),
    405: ("El método HTTP no está permitido", "METODO_NO_PERMITIDO"),
    409: ("La operación genera un conflicto", "CONFLICTO"),
    422: ("Los datos de la solicitud no son válidos", "ERROR_VALIDACION"),
    429: ("Demasiadas solicitudes. Inténtelo más tarde", "LIMITE_SOLICITUDES"),
    500: ("Ocurrió un error interno. Inténtelo más tarde", "ERROR_INTERNO"),
    503: ("El servicio no se encuentra disponible temporalmente", "SERVICIO_NO_DISPONIBLE"),
}


def _error_response(status_code, message, code, headers=None):
    if not is_body_allowed_for_status_code(status_code):
        return Response(status_code=status_code, headers=headers)
    return JSONResponse(status_code=status_code, content=respuesta_error(message, code), headers=headers)


@api.exception_handler(AppError)
async def app_error_handler(request, exc):
    return _error_response(exc.status_code, exc.message, exc.code, exc.headers)


@api.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    message, code = HTTP_ERRORS[422]
    return _error_response(422, message, code)


@api.exception_handler(HTTPException)
async def http_error_handler(request, exc):
    message, code = HTTP_ERRORS.get(exc.status_code, ("La solicitud no pudo procesarse", "ERROR_HTTP"))
    return _error_response(exc.status_code, message, code, exc.headers)


@api.exception_handler(Exception)
async def unexpected_error_handler(request, exc):
    logger.error("Error interno no controlado: %s", type(exc).__name__)
    message, code = HTTP_ERRORS[500]
    return _error_response(500, message, code)


@api.get("/")
def root():
    return respuesta_exitosa(f"{settings.APP_NAME} disponible", {
        "nombre": settings.APP_NAME, "version": settings.APP_VERSION,
        "entorno": settings.APP_ENV, "estado": "activo",
    })


@api.get(settings.API_PREFIX.rstrip("/") + "/health", responses={503: {"description": "MySQL no disponible"}})
def health():
    if check_database_connection():
        return respuesta_exitosa("El sistema se encuentra disponible", {
            "estado": "ok", "api": "disponible", "base_de_datos": "conectada",
        })
    raise AppError(503, "La base de datos no se encuentra disponible", "BD_NO_DISPONIBLE")


# Las rutas se registran sobre FastAPI, no sobre el wrapper CORS.
for modulo in (auth_router, usuario_router, rol_router, empresa_router, trabajador_router,
               verificacion_correo_router, autorizacion_salto_vertical_router, evaluacion_imc_router,
               evaluacion_salto_vertical_router, evaluacion_router, auditoria_router,
               notificacion_correo_router, catalogo_router, dashboard_router, reporte_router):
    api.include_router(modulo.router, prefix=settings.API_PREFIX.rstrip('/'), responses={
        400: {'model': RespuestaError, 'description': 'Solicitud inválida'},
        401: {'model': RespuestaError, 'description': 'No autenticado'},
        403: {'model': RespuestaError, 'description': 'Acceso denegado'},
        404: {'model': RespuestaError, 'description': 'Recurso no encontrado'},
        409: {'model': RespuestaError, 'description': 'Conflicto'},
        422: {'model': RespuestaError, 'description': 'Datos no válidos'},
        429: {'model': RespuestaError, 'description': 'Límite de solicitudes'},
        500: {'model': RespuestaError, 'description': 'Error interno'},
        503: {'model': RespuestaError, 'description': 'Servicio no disponible'},
    })


# CORS también debe cubrir los errores 500 generados por FastAPI.
app = CORSMiddleware(
    api, allow_origins=settings.CORS_ORIGINS,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
    expose_headers=["Content-Disposition"],
)
