"""Registro y exportación de las trece entidades oficiales."""

from app.models.rol import Rol
from app.models.usuario import Usuario
from app.models.auditoria import Auditoria
from app.models.empresa import Empresa
from app.models.trabajador import Trabajador
from app.models.tipo_evaluacion import TipoEvaluacion
from app.models.clasificacion_imc import ClasificacionIMC
from app.models.evaluacion import Evaluacion
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.models.notificacion_correo import NotificacionCorreo

from app.models.verificacion_correo import VerificacionCorreo
from app.models.autorizacion_salto_vertical import AutorizacionSaltoVertical

__all__ = [
    "VerificacionCorreo",
    "AutorizacionSaltoVertical",
    "Rol",
    "Usuario",
    "Auditoria",
    "Empresa",
    "Trabajador",
    "TipoEvaluacion",
    "ClasificacionIMC",
    "Evaluacion",
    "EvaluacionIMC",
    "EvaluacionSaltoVertical",
    "NotificacionCorreo",
]
