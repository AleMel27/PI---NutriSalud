from datetime import date, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.empresa import Empresa
from app.models.enums import EstadoVerificacionCorreo as Estado
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.models.verificacion_correo import VerificacionCorreo
from app.schemas.verificacion_correo import VerificacionCorreoSolicitud, VerificacionCorreoConfirmacion, VerificacionCorreoReenvio
from app.services import verificacion_correo_service as servicio
from app.utils import otp, correo
from tests.unit.datos import EMPRESA_RESPUESTA, TRABAJADOR_RESPUESTA, FECHA


@pytest.fixture
def entorno(db, monkeypatch):
    settings = Settings(_env_file=None, DB_USER="ficticio", MAIL_ENABLED=True, MAIL_SERVER="smtp.example.com",
                        MAIL_FROM="origen@example.com", MAIL_USERNAME="ficticio", MAIL_PASSWORD="ficticia",
                        EMAIL_VERIFICATION_SECRET_KEY="otp-ficticia-para-pruebas-de-32-bytes")
    for modulo in [servicio, otp, correo]:
        monkeypatch.setattr(modulo, "get_settings", lambda: settings)
    ahora = FECHA + timedelta(minutes=1)
    monkeypatch.setattr(servicio, "ahora_peru", lambda: ahora.replace(tzinfo=timezone(timedelta(hours=-5))))
    trabajador = Trabajador(**dict(TRABAJADOR_RESPUESTA, fecha_nacimiento=date(1990, 1, 1)))
    empresa = Empresa(**EMPRESA_RESPUESTA)
    actor = Usuario(id_usuario=9, activo=True)
    solicitud = VerificacionCorreo(id_verificacion=11, id_trabajador=1, correo_destino=trabajador.correo,
        codigo_hash=otp.calcular_hmac(SecretStr("012345"), id_trabajador=1, correo=trabajador.correo, id_verificacion=11),
        estado=Estado.PENDIENTE, intentos=0, fecha_creacion=FECHA,
        fecha_expiracion=FECHA + timedelta(minutes=10), fecha_verificacion=None)
    funciones = {"autorizar": Mock(return_value=actor), "trabajador_buscar": Mock(return_value=trabajador),
                 "empresa_buscar": Mock(return_value=empresa), "ultima": Mock(return_value=None),
                 "periodo": Mock(return_value=[]), "cancelar": Mock(return_value=0), "actualizar": Mock(),
                 "auditar": Mock(), "enviar": Mock(), "buscar_solicitud": Mock(return_value=solicitud)}
    def registrar(session, entidad):
        entidad.id_verificacion = 11
        return entidad
    funciones["registrar"] = Mock(side_effect=registrar)
    monkeypatch.setattr(servicio, "autorizar_actor", funciones["autorizar"])
    monkeypatch.setattr(servicio.trabajador_repository, "buscar_por_id", funciones["trabajador_buscar"])
    monkeypatch.setattr(servicio.empresa_repository, "buscar_por_id", funciones["empresa_buscar"])
    for nombre, clave in [("obtener_ultima", "ultima"), ("listar_ids_en_periodo", "periodo"),
                          ("cancelar_pendientes", "cancelar"), ("actualizar", "actualizar"),
                          ("registrar", "registrar"), ("buscar_por_id", "buscar_solicitud")]:
        monkeypatch.setattr(servicio.repository, nombre, funciones[clave])
    monkeypatch.setattr(servicio.usuario_repository, "buscar_por_id", Mock(return_value=actor))
    monkeypatch.setattr(servicio.auditoria_service, "registrar", funciones["auditar"])
    monkeypatch.setattr(correo, "enviar_correo", funciones["enviar"])
    monkeypatch.setattr(otp, "generar_codigo", Mock(return_value=SecretStr("012345")))
    entrada = VerificacionCorreoSolicitud(id_trabajador=1, correo_destino=trabajador.correo)
    return SimpleNamespace(settings=settings, ahora=ahora, trabajador=trabajador, empresa=empresa,
                           actor=actor, solicitud=solicitud, entrada=entrada, **funciones)


def confirmacion(entorno, codigo="012345"):
    return VerificacionCorreoConfirmacion(**entorno.entrada.model_dump(), codigo=codigo)


@pytest.mark.parametrize("reenvio", [False, True])
def test_solicitud_y_reenvio_confirmados_antes_de_enviar(db, entorno, reenvio, caplog):
    orden = []
    db.commit.side_effect = lambda: orden.append("commit")
    entorno.enviar.side_effect = lambda *args: orden.append("enviar")
    if reenvio:
        salida = servicio.reenviar(db, VerificacionCorreoReenvio(**entorno.entrada.model_dump()), actor=entorno.actor)
    else:
        salida = servicio.solicitar(db, entorno.entrada, actor=entorno.actor)
    entidad = entorno.registrar.call_args.args[1]
    assert salida.estado == Estado.PENDIENTE and salida.intentos == 0
    assert salida.fecha_expiracion - salida.fecha_creacion == timedelta(minutes=entorno.settings.EMAIL_VERIFICATION_EXPIRE_MINUTES)
    assert entidad.codigo_hash != "0" * 64
    assert otp.verificar_codigo(SecretStr("012345"), entidad.codigo_hash, id_trabajador=1,
                                correo=entorno.trabajador.correo, id_verificacion=11)
    assert orden == ["commit", "enviar"]
    assert entorno.enviar.call_args.args[1] == entorno.trabajador.correo
    evento = entorno.auditar.call_args.args[1]
    assert evento.accion == ("REENVIAR_VERIFICACION" if reenvio else "SOLICITAR_VERIFICACION")
    assert evento.detalle is None
    assert "012345" not in salida.model_dump_json() + evento.model_dump_json() + caplog.text
    assert "codigo_hash" not in salida.model_dump_json()
    db.rollback.assert_not_called()
    db.close.assert_not_called()


@pytest.mark.parametrize("problema,codigo", [("permiso", "ACCESO_DENEGADO"), ("ausente", "TRABAJADOR_NO_ENCONTRADO"),
    ("desaparece", "TRABAJADOR_NO_ENCONTRADO"), ("empresa", "ACCESO_DENEGADO"), ("asociacion", "ACCESO_DENEGADO"),
    ("inactivo", "TRABAJADOR_INACTIVO"), ("empresa_inactiva", "EMPRESA_INACTIVA"),
    ("correo", "CORREO_MODIFICADO"), ("verificado", "CORREO_YA_VERIFICADO")])
def test_rechazos_antes_de_crear(db, entorno, problema, codigo):
    if problema == "permiso":
        entorno.autorizar.side_effect = AppError(403, "No tiene permisos para realizar esta operación", "ACCESO_DENEGADO")
    elif problema == "ausente":
        entorno.trabajador_buscar.return_value = None
    elif problema == "desaparece":
        entorno.trabajador_buscar.side_effect = [entorno.trabajador, None]
    elif problema == "empresa":
        entorno.empresa_buscar.return_value = None
    elif problema == "asociacion":
        entorno.empresa.id_empresa = 2
    elif problema == "inactivo":
        entorno.trabajador.activo = False
    elif problema == "empresa_inactiva":
        entorno.empresa.activo = False
    elif problema == "correo":
        entorno.entrada.correo_destino = "arbitrario@example.com"
    else:
        entorno.trabajador.correo_verificado = True
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, entorno.entrada, actor=entorno.actor)
    assert error.value.code == codigo
    entorno.registrar.assert_not_called()
    entorno.enviar.assert_not_called()
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


@pytest.mark.parametrize("limite", ["intervalo", "hora"])
def test_limites_usan_persistencia_del_trabajador_sin_filtro_correo(db, entorno, limite):
    if limite == "intervalo":
        entorno.solicitud.fecha_creacion = entorno.ahora - timedelta(seconds=59)
        entorno.ultima.return_value = entorno.solicitud
    else:
        entorno.periodo.return_value = list(range(entorno.settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR))
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, entorno.entrada, actor=entorno.actor)
    assert error.value.status_code == 429
    assert error.value.code == ("REENVIO_PREMATURO" if limite == "intervalo" else "LIMITE_SOLICITUDES")
    entorno.ultima.assert_called_once_with(db, 1, bloquear=True)
    if limite == "hora":
        entorno.periodo.assert_called_once_with(db, 1, entorno.ahora - timedelta(hours=1) + timedelta(seconds=1),
                                               entorno.ahora + timedelta(seconds=1), entorno.settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR)
    entorno.registrar.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize("problema", ["deshabilitado", "smtp", "clave"])
def test_configuracion_invalida_no_crea_solicitud(db, entorno, problema):
    if problema == "deshabilitado":
        entorno.settings.MAIL_ENABLED = False
    elif problema == "smtp":
        entorno.settings.MAIL_SERVER = ""
    else:
        entorno.settings.EMAIL_VERIFICATION_SECRET_KEY = SecretStr("")
    with pytest.raises(AppError if problema != "clave" else ValueError):
        servicio.solicitar(db, entorno.entrada, actor=entorno.actor)
    entorno.registrar.assert_not_called()
    entorno.enviar.assert_not_called()
    db.rollback.assert_called_once()


def test_confirmacion_correcta_atomica(db, entorno):
    entorno.ultima.return_value = entorno.solicitud
    entorno.cancelar.return_value = 2
    salida = servicio.confirmar(db, confirmacion(entorno), actor=entorno.actor)
    assert salida.estado == Estado.VERIFICADO and salida.fecha_verificacion == entorno.ahora
    assert entorno.trabajador.correo_verificado and entorno.trabajador.fecha_verificacion_correo == entorno.ahora
    assert [c.args[1].accion for c in entorno.auditar.call_args_list] == ["CONFIRMAR_VERIFICACION", "CANCELAR_VERIFICACIONES"]
    entorno.actualizar.assert_called_once()
    db.commit.assert_called_once()
    db.rollback.assert_not_called()
    entorno.enviar.assert_not_called()


@pytest.mark.parametrize("intentos,codigo,estado", [(0, "CODIGO_INCORRECTO", Estado.PENDIENTE),
                                                    (4, "LIMITE_INTENTOS", Estado.BLOQUEADO),
                                                    (5, "LIMITE_INTENTOS", Estado.BLOQUEADO)])
def test_intentos_y_bloqueo_persisten_aunque_se_lance_error(db, entorno, intentos, codigo, estado):
    entorno.ultima.return_value = entorno.solicitud
    entorno.solicitud.intentos = intentos
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(entorno, "999999"), actor=entorno.actor)
    assert error.value.code == codigo and entorno.solicitud.estado == estado
    assert entorno.solicitud.intentos == min(intentos + 1, 5)
    db.commit.assert_called_once()
    db.rollback.assert_not_called()
    assert entorno.auditar.call_args.args[1].accion == ("BLOQUEAR_VERIFICACION" if estado == Estado.BLOQUEADO else "INTENTAR_VERIFICACION")


@pytest.mark.parametrize("diferencia", [0, -1])
def test_expiracion_en_limite_exacto_se_confirma(db, entorno, diferencia):
    entorno.ultima.return_value = entorno.solicitud
    entorno.solicitud.fecha_expiracion = entorno.ahora + timedelta(seconds=diferencia)
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(entorno), actor=entorno.actor)
    assert error.value.code == "CODIGO_EXPIRADO" and entorno.solicitud.estado == Estado.EXPIRADO
    assert entorno.solicitud.intentos == 0
    db.commit.assert_called_once()
    db.rollback.assert_not_called()


@pytest.mark.parametrize("estado,codigo", [(Estado.VERIFICADO, "CODIGO_UTILIZADO"), (Estado.CANCELADO, "CODIGO_CANCELADO"),
                                          (Estado.EXPIRADO, "CODIGO_EXPIRADO"), (Estado.BLOQUEADO, "LIMITE_INTENTOS")])
def test_estados_terminales_no_reutilizables(db, entorno, estado, codigo):
    entorno.solicitud.estado = estado
    entorno.ultima.return_value = entorno.solicitud
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(entorno), actor=entorno.actor)
    assert error.value.code == codigo
    entorno.actualizar.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize("caso,codigo", [("ausente", "VERIFICACION_NO_ENCONTRADA"), ("anterior", "CORREO_MODIFICADO"),
                                        ("verificado", "CORREO_YA_VERIFICADO")])
def test_confirmacion_no_acepta_contexto_incompatible(db, entorno, caso, codigo):
    if caso != "ausente":
        entorno.ultima.return_value = entorno.solicitud
    if caso == "anterior":
        entorno.solicitud.correo_destino = "anterior@example.com"
    elif caso == "verificado":
        entorno.trabajador.correo_verificado = True
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(entorno), actor=entorno.actor)
    assert error.value.code == codigo
    db.commit.assert_not_called()


@pytest.mark.parametrize("paso", ["auditar", "commit"])
@pytest.mark.parametrize("confirmar", [False, True])
def test_fallos_revierte_unidad_y_no_envia(db, entorno, paso, confirmar):
    fallo = OperationalError("ficticio", {}, Exception("mensaje interno ficticio"))
    if paso == "auditar":
        entorno.auditar.side_effect = fallo
    else:
        db.commit.side_effect = fallo
    entorno.ultima.return_value = entorno.solicitud if confirmar else None
    with pytest.raises(OperationalError) as error:
        if confirmar:
            servicio.confirmar(db, confirmacion(entorno), actor=entorno.actor)
        else:
            servicio.solicitar(db, entorno.entrada, actor=entorno.actor)
    assert error.value is fallo
    db.rollback.assert_called_once()
    entorno.enviar.assert_not_called()


def test_fallo_envio_compensa_solo_solicitud_exacta(db, entorno):
    def fallar(config, destino, asunto, plantilla, contenido):
        entorno.buscar_solicitud.return_value = entorno.registrar.call_args.args[1]
        raise RuntimeError("credencial SMTP ficticia")
    entorno.enviar.side_effect = fallar
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, entorno.entrada, actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (503, "CORREO_NO_DISPONIBLE")
    assert "credencial" not in str(error.value)
    entorno.buscar_solicitud.assert_called_once_with(db, 11, bloquear=True)
    assert entorno.registrar.call_args.args[1].estado == Estado.CANCELADO
    assert entorno.auditar.call_args.args[1].accion == "CANCELAR_VERIFICACION"
    assert db.commit.call_count == 2


@pytest.mark.parametrize("estado", list(Estado))
def test_compensacion_preserva_terminales_y_no_revisa_solicitud_posterior(db, entorno, estado):
    entorno.solicitud.estado = estado
    servicio._compensar(db, 11, 9)
    if estado == Estado.PENDIENTE:
        assert entorno.solicitud.estado == Estado.CANCELADO
        db.commit.assert_called_once()
    else:
        assert entorno.solicitud.estado == estado
        entorno.actualizar.assert_not_called()
        db.rollback.assert_called_once()
    entorno.ultima.assert_not_called()


def test_compensacion_solicitud_eliminada_no_modifica_otras(db, entorno):
    entorno.buscar_solicitud.return_value = None
    servicio._compensar(db, 11, 9)
    entorno.actualizar.assert_not_called()
    db.rollback.assert_called_once()


def test_compensacion_sin_actor_existente_audita_como_sistema(db, entorno):
    servicio.usuario_repository.buscar_por_id.return_value = None
    servicio._compensar(db, 11, 9)
    assert entorno.auditar.call_args.args[1].id_usuario is None
    db.commit.assert_called_once()


def test_compensacion_fallida_no_oculta_error_de_persistencia(db, entorno):
    entorno.auditar.side_effect = RuntimeError("fallo ficticio de persistencia")
    with pytest.raises(RuntimeError):
        servicio._compensar(db, 11, 9)
    db.rollback.assert_called_once()
    db.commit.assert_not_called()
