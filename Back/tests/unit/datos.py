"""Datos sintéticos válidos compartidos. Cada prueba usa dict(...) para copiarlos."""
from datetime import datetime, timedelta

FECHA = datetime(2026, 11, 29, 12)
ROL = {"nombre": "MEDICO_OCUPACIONAL", "descripcion": None}
ROL_RESPUESTA = dict(ROL, id_rol=1)
USUARIO = {
    "id_rol": 1, "nombres": "María del Carmen", "apellidos": "Ramírez de la Cruz",
    "correo": "persona@empresa.pe", "nombre_usuario": "mramirez", "activo": True,
}
USUARIO_RESPUESTA = dict(USUARIO, id_usuario=1, ultimo_acceso=None,
                         fecha_creacion=FECHA, fecha_actualizacion=FECHA)
EMPRESA = {
    "ruc": "12345678901", "razon_social": "Compañía de Atención Nutricional",
    "nombre_contacto": None, "correo_contacto": None, "telefono": None,
    "direccion": None, "activo": True,
}
EMPRESA_RESPUESTA = dict(EMPRESA, id_empresa=1, fecha_creacion=FECHA, fecha_actualizacion=FECHA)
TRABAJADOR = {
    "id_empresa": 1, "tipo_documento": "DNI", "numero_documento": "01234567",
    "nombres": "María del Carmen", "apellidos": "De la Cruz", "fecha_nacimiento": "1990-01-01",
    "sexo": "F", "correo": "persona@empresa.pe", "telefono": None, "cargo": None,
    "area": None, "activo": True,
}
TRABAJADOR_RESPUESTA = dict(TRABAJADOR, id_trabajador=1, correo_verificado=False,
    fecha_verificacion_correo=None, fecha_creacion=FECHA, fecha_actualizacion=FECHA)
VERIFICACION = {
    "id_trabajador": 1, "correo_destino": "persona@empresa.pe", "codigo_hash": "a" * 64,
    "estado": "PENDIENTE", "intentos": 0, "fecha_creacion": FECHA,
    "fecha_expiracion": FECHA + timedelta(minutes=10), "fecha_verificacion": None,
}
VERIFICACION_ESTADO = {"estado": "PENDIENTE", "intentos": 0, "fecha_creacion": FECHA,
    "fecha_expiracion": FECHA + timedelta(minutes=10), "fecha_verificacion": None}
VERIFICACION_RESPUESTA = dict(VERIFICACION_ESTADO, id_verificacion=1, id_trabajador=1,
    correo_destino="persona@empresa.pe")
SOLICITUD = {"id_trabajador": 1, "correo_destino": "persona@empresa.pe"}
AUTORIZACION = {
    "id_trabajador": 1, "id_medico": 2, "estado": "AUTORIZADO",
    "observacion": "Revisión médica preventiva", "fecha_decision": FECHA, "fecha_vencimiento": None,
}
AUTORIZACION_PUBLICA = {"id_trabajador": 1, "estado": "AUTORIZADO",
    "observacion": "Revisión médica preventiva", "fecha_vencimiento": datetime.now().replace(microsecond=0) + timedelta(days=30)}
AUTORIZACION_RESPUESTA = dict(AUTORIZACION, id_autorizacion=1)
TIPO = {"codigo": "IMC", "nombre": "Índice de masa corporal", "descripcion": None}
TIPO_RESPUESTA = dict(TIPO, id_tipo_evaluacion=1)
CLASIFICACION = {"nombre": "Ejemplo técnico", "imc_minimo": "18.50", "imc_maximo": "25.00", "orden": 0}
CLASIFICACION_RESPUESTA = dict(CLASIFICACION, id_clasificacion=1)
EVALUACION = {"id_trabajador": 1, "fecha_evaluacion": FECHA, "observaciones": None}
EVALUACION_INTERNA = dict(EVALUACION, id_tipo_evaluacion=1, id_usuario_registro=1)
EVALUACION_RESPUESTA = dict(EVALUACION_INTERNA, id_evaluacion=1, fecha_registro=FECHA)
IMC = {"peso_kg": "70.50", "talla_m": "1.72"}
IMC_INTERNO = dict(IMC, id_evaluacion=1, imc="23.83", id_clasificacion=1)
IMC_RESPUESTA = dict(IMC_INTERNO, evaluacion=EVALUACION_RESPUESTA, clasificacion=CLASIFICACION_RESPUESTA)
SALTO = {"peso_kg": "70.00", "alcance_pie_cm": "200.0", "alcance_salto_cm": "250.0"}
SALTO_INTERNO = dict(SALTO, id_evaluacion=1, id_autorizacion=1, altura_salto_cm="50.0", potencia_pico_w="4151.00")
SALTO_RESPUESTA = dict(SALTO_INTERNO, evaluacion=dict(EVALUACION_RESPUESTA, id_tipo_evaluacion=2))
NOTIFICACION = {"id_evaluacion": 1, "correo_destino": "persona@empresa.pe", "asunto": "Resultados preventivos", "tipo": "RESULTADO"}
NOTIFICACION_ESTADO = {"estado": "PENDIENTE", "intentos": 0, "mensaje_error": None, "fecha_envio": None}
NOTIFICACION_RESPUESTA = dict(NOTIFICACION, **NOTIFICACION_ESTADO, id_notificacion=1, fecha_creacion=FECHA)
AUDITORIA = {"id_usuario": None, "accion": "ACTUALIZAR", "entidad": None, "id_entidad": None,
    "detalle": None, "direccion_ip": None}
AUDITORIA_RESPUESTA = dict(AUDITORIA, id_auditoria=1, fecha=FECHA)
PASSWORD = {"password": "  ab  "}
LOGIN = {"nombre_usuario": "mramirez", "password": "  ab  "}
TOKEN = {"access_token": "token-sintetico", "token_type": "bearer"}
AUTH = dict(TOKEN, usuario=USUARIO_RESPUESTA)
CAMBIO_PASSWORD = {"password_actual": "abcdef", "password_nuevo": "  ab  "}
