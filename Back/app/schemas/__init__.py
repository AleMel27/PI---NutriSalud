"""Contratos de dominio implementados; dashboard y reportes quedan pendientes."""

from app.schemas.rol import (
    RolBase,
    RolCreateInterno,
    RolResponse,
)
from app.schemas.tipo_evaluacion import (
    TipoEvaluacionBase,
    TipoEvaluacionCreateInterno,
    TipoEvaluacionResponse,
)
from app.schemas.clasificacion_imc import (
    ClasificacionIMCBase,
    ClasificacionIMCCreateInterno,
    ClasificacionIMCUpdateInterno,
    ClasificacionIMCResponse,
)
from app.schemas.empresa import (
    EmpresaBase,
    EmpresaCreate,
    EmpresaUpdate,
    EmpresaResponse,
)
from app.schemas.usuario import (
    UsuarioBase,
    UsuarioCreate,
    UsuarioUpdate,
    UsuarioPasswordUpdate,
    UsuarioResponse,
)
from app.schemas.trabajador import (
    TrabajadorBase,
    TrabajadorCreate,
    TrabajadorUpdate,
    TrabajadorResponse,
)
from app.schemas.evaluacion import (
    EvaluacionBase,
    EvaluacionCreateInterna,
    EvaluacionResponse,
)
from app.schemas.evaluacion_imc import (
    EvaluacionIMCBase,
    EvaluacionIMCCreate,
    EvaluacionIMCUpdate,
    EvaluacionIMCCreateInterno,
    EvaluacionIMCResponse,
)
from app.schemas.evaluacion_salto_vertical import (
    EvaluacionSaltoVerticalBase,
    EvaluacionSaltoVerticalCreate,
    EvaluacionSaltoVerticalUpdate,
    EvaluacionSaltoVerticalCreateInterno,
    EvaluacionSaltoVerticalResponse,
)
from app.schemas.notificacion_correo import (
    NotificacionCorreoBase,
    NotificacionCorreoCreateInterno,
    NotificacionCorreoEstadoInterno,
    NotificacionCorreoResponse,
)
from app.schemas.auditoria import (
    AuditoriaBase,
    AuditoriaCreateInterna,
    AuditoriaResponse,
)
from app.schemas.auth import (
    LoginRequest,
    TokenResponse,
    AuthResponse,
    CambioPasswordRequest,
)

from app.schemas.verificacion_correo import (
    VerificacionCorreoSolicitud,
    VerificacionCorreoConfirmacion,
    VerificacionCorreoReenvio,
    VerificacionCorreoCreateInterno,
    VerificacionCorreoEstadoInterno,
    VerificacionCorreoResponse,
)
from app.schemas.autorizacion_salto_vertical import (
    AutorizacionSaltoVerticalCreate,
    AutorizacionSaltoVerticalCreateInterno,
    AutorizacionSaltoVerticalResponse,
    AutorizacionSaltoVerticalHistorial,
    AutorizacionSaltoVerticalEstadoResponse,
)

__all__ = [
    "VerificacionCorreoSolicitud",
    "VerificacionCorreoConfirmacion",
    "VerificacionCorreoReenvio",
    "VerificacionCorreoCreateInterno",
    "VerificacionCorreoEstadoInterno",
    "VerificacionCorreoResponse",
    "AutorizacionSaltoVerticalCreate",
    "AutorizacionSaltoVerticalCreateInterno",
    "AutorizacionSaltoVerticalResponse",
    "AutorizacionSaltoVerticalHistorial",
    "AutorizacionSaltoVerticalEstadoResponse",

    "RolBase",
    "RolCreateInterno",
    "RolResponse",
    "TipoEvaluacionBase",
    "TipoEvaluacionCreateInterno",
    "TipoEvaluacionResponse",
    "ClasificacionIMCBase",
    "ClasificacionIMCCreateInterno",
    "ClasificacionIMCUpdateInterno",
    "ClasificacionIMCResponse",
    "EmpresaBase",
    "EmpresaCreate",
    "EmpresaUpdate",
    "EmpresaResponse",
    "UsuarioBase",
    "UsuarioCreate",
    "UsuarioUpdate",
    "UsuarioPasswordUpdate",
    "UsuarioResponse",
    "TrabajadorBase",
    "TrabajadorCreate",
    "TrabajadorUpdate",
    "TrabajadorResponse",
    "EvaluacionBase",
    "EvaluacionCreateInterna",
    "EvaluacionResponse",
    "EvaluacionIMCBase",
    "EvaluacionIMCCreate",
    "EvaluacionIMCUpdate",
    "EvaluacionIMCCreateInterno",
    "EvaluacionIMCResponse",
    "EvaluacionSaltoVerticalBase",
    "EvaluacionSaltoVerticalCreate",
    "EvaluacionSaltoVerticalUpdate",
    "EvaluacionSaltoVerticalCreateInterno",
    "EvaluacionSaltoVerticalResponse",
    "NotificacionCorreoBase",
    "NotificacionCorreoCreateInterno",
    "NotificacionCorreoEstadoInterno",
    "NotificacionCorreoResponse",
    "AuditoriaBase",
    "AuditoriaCreateInterna",
    "AuditoriaResponse",
    "LoginRequest",
    "TokenResponse",
    "AuthResponse",
    "CambioPasswordRequest",
]
