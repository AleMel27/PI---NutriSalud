from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastapi_mail import FastMail
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.enums import EstadoVerificacionCorreo as Estado, RolNombre
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import auditoria_repository
from app.schemas.trabajador import TrabajadorUpdate
from app.schemas.verificacion_correo import VerificacionCorreoReenvio, VerificacionCorreoSolicitud
from app.services import verificacion_correo_service as servicio, trabajador_service
from app.utils import correo, otp
from tests.integration.otp_datos import entorno_otp, actores_et, roles_rbac, solicitud, confirmacion, crear_solicitud


def test_solicitud_hmac_confirmacion_y_consumo_unico(db, entorno_otp, motor_pruebas, monkeypatch, caplog):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    def enviar(*args):
        assert not db.in_transaction(), "SMTP no debe retener una transacción"
        e.transporte(*args)
    monkeypatch.setattr(correo, "enviar_correo", enviar)
    respuesta = servicio.solicitar(db, solicitud(e), actor=actor)
    codigo = e.buzon[-1].codigo
    assert respuesta.estado == Estado.PENDIENTE
    assert "codigo_hash" not in respuesta.model_dump_json()
    assert codigo.get_secret_value() not in respuesta.model_dump_json() + caplog.text
    with Session(motor_pruebas) as lector:
        registro = lector.get(VerificacionCorreo, respuesta.id_verificacion)
        assert len(registro.codigo_hash) == 64 and registro.codigo_hash != "0" * 64
        assert otp.verificar_codigo(codigo, registro.codigo_hash, id_trabajador=e.trabajador_id,
                                    correo=e.correo, id_verificacion=registro.id_verificacion)
    salida = servicio.confirmar(db, confirmacion(e, codigo), actor=actor)
    assert salida.estado == Estado.VERIFICADO and salida.fecha_verificacion == e.reloj.ahora
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(e, codigo), actor=actor)
    assert error.value.code == "CODIGO_UTILIZADO"
    with Session(motor_pruebas) as lector:
        trabajador = lector.get(Trabajador, e.trabajador_id)
        assert trabajador.correo_verificado and trabajador.fecha_verificacion_correo == salida.fecha_verificacion
        acciones = lector.scalars(select(Auditoria.accion).where(Auditoria.entidad == "verificacion_correo",
            Auditoria.id_entidad == respuesta.id_verificacion)).all()
        assert sorted(acciones) == ["CONFIRMAR_VERIFICACION", "SOLICITAR_VERIFICACION"]


def test_reenvio_intervalo_exacto_cancela_y_conserva_historia(db, entorno_otp):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.ADMINISTRADOR])
    primera = servicio.solicitar(db, solicitud(e), actor=actor)
    e.reloj.ahora += timedelta(seconds=e.settings.EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS - 1)
    with pytest.raises(AppError) as error:
        servicio.reenviar(db, VerificacionCorreoReenvio(**solicitud(e).model_dump()), actor=actor)
    assert (error.value.status_code, error.value.code) == (429, "REENVIO_PREMATURO")
    e.reloj.ahora += timedelta(seconds=1)
    nueva = servicio.reenviar(db, VerificacionCorreoReenvio(**solicitud(e).model_dump()), actor=actor)
    anterior = db.get(VerificacionCorreo, primera.id_verificacion)
    actual = db.get(VerificacionCorreo, nueva.id_verificacion)
    assert anterior.estado == Estado.CANCELADO and actual.estado == Estado.PENDIENTE
    assert anterior.codigo_hash != actual.codigo_hash and primera.id_verificacion != nueva.id_verificacion
    assert db.scalar(select(func.count()).select_from(VerificacionCorreo).where(
        VerificacionCorreo.id_trabajador == e.trabajador_id)) == 2


def test_intentos_fallidos_y_bloqueo_persisten_realmente(db, entorno_otp, motor_pruebas):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    registro, codigo = crear_solicitud(db, e)
    identifier = registro.id_verificacion
    db.commit()
    incorrecto = SecretStr("999999" if codigo.get_secret_value() != "999999" else "888888")
    maximo = e.settings.EMAIL_VERIFICATION_MAX_ATTEMPTS
    for intento in range(1, maximo + 1):
        with pytest.raises(AppError) as error:
            servicio.confirmar(db, confirmacion(e, incorrecto), actor=actor)
        assert error.value.code == ("CODIGO_INCORRECTO" if intento < maximo else "LIMITE_INTENTOS")
        assert not db.in_transaction()
        with Session(motor_pruebas) as lector:
            actual = lector.get(VerificacionCorreo, identifier)
            assert actual.intentos == intento
            assert actual.estado == (Estado.PENDIENTE if intento < maximo else Estado.BLOQUEADO)
            assert not lector.get(Trabajador, e.trabajador_id).correo_verificado
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(e, codigo), actor=actor)
    assert error.value.code == "LIMITE_INTENTOS"
    assert db.get(VerificacionCorreo, identifier).intentos == maximo


def test_expiracion_exacta_persistida(db, entorno_otp, motor_pruebas):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    registro, codigo = crear_solicitud(db, e)
    identifier, vencimiento = registro.id_verificacion, registro.fecha_expiracion
    db.commit()
    e.reloj.ahora = vencimiento
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(e, codigo), actor=actor)
    assert (error.value.status_code, error.value.code) == (400, "CODIGO_EXPIRADO")
    with Session(motor_pruebas) as lector:
        assert lector.get(VerificacionCorreo, identifier).estado == Estado.EXPIRADO
        assert not lector.get(Trabajador, e.trabajador_id).correo_verificado


def test_limite_horario_incluye_estados_y_correos_anteriores(db, entorno_otp):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.ADMINISTRADOR])
    for numero, estado in enumerate(Estado):
        crear_solicitud(db, e, creada=e.reloj.ahora - timedelta(minutes=numero + 2), estado=estado,
                        correo_destino="anterior@example.com")
    db.commit()
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, solicitud(e), actor=actor)
    assert (error.value.status_code, error.value.code) == (429, "LIMITE_SOLICITUDES")
    assert len(e.buzon) == 0
    assert db.scalar(select(func.count()).select_from(VerificacionCorreo).where(
        VerificacionCorreo.id_trabajador == e.trabajador_id)) == len(Estado)


@pytest.mark.parametrize("segundos,aceptada", [(0, True), (1, False)])
def test_ventana_horaria_excluye_limite_inicial(db, entorno_otp, segundos, aceptada):
    e = entorno_otp
    e.settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR = 1
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    crear_solicitud(db, e, creada=e.reloj.ahora - timedelta(hours=1) + timedelta(seconds=segundos), estado=Estado.CANCELADO)
    db.commit()
    if aceptada:
        assert servicio.solicitar(db, solicitud(e), actor=actor).estado == Estado.PENDIENTE
    else:
        with pytest.raises(AppError) as error:
            servicio.solicitar(db, solicitud(e), actor=actor)
        assert error.value.code == "LIMITE_SOLICITUDES"


@pytest.mark.parametrize("operacion", ["solicitar", "reenviar", "confirmar"])
def test_medico_no_gestiona_codigos(db, entorno_otp, operacion):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.MEDICO_OCUPACIONAL])
    datos = confirmacion(e, SecretStr("012345")) if operacion == "confirmar" else solicitud(e)
    with pytest.raises(AppError) as error:
        getattr(servicio, operacion)(db, datos, actor=actor)
    assert (error.value.status_code, error.value.code) == (403, "ACCESO_DENEGADO")
    assert not e.buzon
    assert db.scalar(select(func.count()).select_from(VerificacionCorreo).where(
        VerificacionCorreo.id_trabajador == e.trabajador_id)) == 0


@pytest.mark.parametrize("problema", ["deshabilitado", "smtp", "destino"])
def test_no_crea_ni_envia_si_configuracion_o_destino_incorrectos(db, entorno_otp, problema):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.ADMINISTRADOR])
    request = solicitud(e)
    if problema == "deshabilitado":
        e.settings.MAIL_ENABLED = False
    elif problema == "smtp":
        e.settings.MAIL_SERVER = ""
    else:
        request = request.model_copy(update={"correo_destino": "ajeno@example.com"})
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, request, actor=actor)
    assert error.value.code == ("CORREO_MODIFICADO" if problema == "destino" else "CORREO_NO_DISPONIBLE")
    assert not e.buzon
    assert db.scalar(select(func.count()).select_from(VerificacionCorreo).where(
        VerificacionCorreo.id_trabajador == e.trabajador_id)) == 0


def test_cambio_correo_invalida_otp_y_no_reinicia_cuota(db, entorno_otp):
    e = entorno_otp
    e.settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR = 1
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    primera = servicio.solicitar(db, solicitud(e), actor=actor)
    codigo = e.buzon[-1].codigo
    anterior = confirmacion(e, codigo)
    trabajador_service.actualizar(db, e.trabajador_id, TrabajadorUpdate(correo="nuevo@example.com"), actor=actor)
    assert db.get(VerificacionCorreo, primera.id_verificacion).estado == Estado.CANCELADO
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, anterior, actor=actor)
    assert error.value.code == "CORREO_MODIFICADO"
    e.correo = "nuevo@example.com"
    with pytest.raises(AppError) as error:
        servicio.confirmar(db, confirmacion(e, codigo), actor=actor)
    assert error.value.code == "CORREO_MODIFICADO"
    e.reloj.ahora += timedelta(seconds=e.settings.EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS)
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, solicitud(e), actor=actor)
    assert error.value.code == "LIMITE_SOLICITUDES"
    assert not db.get(Trabajador, e.trabajador_id).correo_verificado


@pytest.mark.parametrize("operacion", ["solicitar", "correcto", "incorrecto"])
def test_error_real_auditoria_revierte_unidad(db, entorno_otp, motor_pruebas, monkeypatch, operacion):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    identifier, codigo = None, None
    if operacion != "solicitar":
        registro, codigo = crear_solicitud(db, e)
        identifier = registro.id_verificacion
        db.commit()
    original = auditoria_repository.registrar
    def fallar(session, evento):
        evento.accion = None
        return original(session, evento)
    monkeypatch.setattr(auditoria_repository, "registrar", fallar)
    with pytest.raises(IntegrityError) as error:
        if operacion == "solicitar":
            servicio.solicitar(db, solicitud(e), actor=actor)
        else:
            incorrecto = SecretStr("999999" if codigo.get_secret_value() != "999999" else "888888")
            servicio.confirmar(db, confirmacion(e, codigo if operacion == "correcto" else incorrecto), actor=actor)
    assert error.value.orig.args[0] == 1048
    with Session(motor_pruebas) as lector:
        if identifier is None:
            assert lector.scalar(select(func.count()).select_from(VerificacionCorreo).where(
                VerificacionCorreo.id_trabajador == e.trabajador_id)) == 0
        else:
            registro = lector.get(VerificacionCorreo, identifier)
            assert registro.estado == Estado.PENDIENTE and registro.intentos == 0
        assert not lector.get(Trabajador, e.trabajador_id).correo_verificado
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == "verificacion_correo", Auditoria.id_usuario == actor.id_usuario)) == 0
    assert not e.buzon


@pytest.mark.parametrize("intercalada", ["ninguna", "reenvio", "confirmacion"])
def test_fallo_envio_compensa_solo_pendiente_exacta(db, entorno_otp, motor_pruebas, monkeypatch, intercalada):
    e = entorno_otp
    actor = db.get(Usuario, e.actores[RolNombre.EVALUADOR])
    ids_posteriores = []
    llamadas = 0
    def transporte(config, destino, asunto, plantilla, contenido):
        nonlocal llamadas
        llamadas += 1
        if llamadas > 1:
            return e.transporte(config, destino, asunto, plantilla, contenido)
        assert not db.in_transaction()
        if intercalada != "ninguna":
            with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as otra:
                otro_actor = otra.get(Usuario, e.actores["otro_admin"])
                if intercalada == "reenvio":
                    e.reloj.ahora += timedelta(seconds=e.settings.EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS)
                    posterior = servicio.reenviar(otra, VerificacionCorreoReenvio(**solicitud(e).model_dump()), actor=otro_actor)
                    ids_posteriores.append(posterior.id_verificacion)
                else:
                    servicio.confirmar(otra, confirmacion(e, SecretStr(contenido["codigo"])), actor=otro_actor)
        raise RuntimeError("fallo SMTP ficticio; no mostrar credencial")
    monkeypatch.setattr(correo, "enviar_correo", transporte)
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, solicitud(e), actor=actor)
    assert (error.value.status_code, error.value.code) == (503, "CORREO_NO_DISPONIBLE")
    assert "credencial" not in str(error.value)
    with Session(motor_pruebas) as lector:
        registros = lector.scalars(select(VerificacionCorreo).where(
            VerificacionCorreo.id_trabajador == e.trabajador_id).order_by(VerificacionCorreo.id_verificacion)).all()
        assert registros[0].estado == (Estado.VERIFICADO if intercalada == "confirmacion" else Estado.CANCELADO)
        if intercalada == "reenvio":
            assert registros[1].id_verificacion == ids_posteriores[0] and registros[1].estado == Estado.PENDIENTE
        assert lector.get(Trabajador, e.trabajador_id).correo_verificado == (intercalada == "confirmacion")
        assert len(registros) == (2 if intercalada == "reenvio" else 1)
        assert registros[0].intentos == 0


def test_fastapi_sync_mail_async_real_sin_compartir_sesion(db, entorno_otp, motor_pruebas, monkeypatch):
    e = entorno_otp
    transporte = AsyncMock()
    monkeypatch.setattr(FastMail, "send_message", transporte)
    monkeypatch.setattr(correo, "enviar_correo", e.enviar_real)
    app = FastAPI()
    @app.post("/prueba")
    def solicitar(request: VerificacionCorreoSolicitud):
        # La Session se crea y utiliza solo en este worker; SMTP no la recibe.
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, e.actores[RolNombre.EVALUADOR])
            return servicio.solicitar(session, request, actor=actor)
    with TestClient(app) as cliente:
        respuesta = cliente.post("/prueba", json=solicitud(e).model_dump())
    assert respuesta.status_code == 200 and respuesta.json()["estado"] == Estado.PENDIENTE
    transporte.assert_awaited_once()
    assert "codigo_hash" not in respuesta.text


def test_select_reales_solicitud_y_confirmacion_acotados(db, entorno_otp, motor_pruebas, consultas):
    e = entorno_otp
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        actor = nueva.get(Usuario, e.actores[RolNombre.EVALUADOR])
        consultas.clear()
        respuesta = servicio.solicitar(nueva, solicitud(e), actor=actor)
        solicitud_selects = len(consultas)
        assert solicitud_selects == 7
    respuesta.model_dump_json()
    assert len(consultas) == solicitud_selects
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        actor = nueva.get(Usuario, e.actores[RolNombre.EVALUADOR])
        consultas.clear()
        confirmada = servicio.confirmar(nueva, confirmacion(e, e.buzon[-1].codigo), actor=actor)
        confirmacion_selects = len(consultas)
        assert confirmacion_selects == 6
    confirmada.model_dump_json()
    assert len(consultas) == confirmacion_selects


def test_cancelacion_sincroniza_filas_actuales_aunque_snapshot_sea_anterior(db, entorno_otp, motor_pruebas):
    from app.repositories import verificacion_correo_repository as repository

    e = entorno_otp
    anterior, _ = crear_solicitud(db, e)
    anterior_id = anterior.id_verificacion
    db.commit()
    anterior = db.get(VerificacionCorreo, anterior_id)
    assert anterior.estado == Estado.PENDIENTE  # Snapshot y objeto precargados.
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as otra:
        original = otra.get(VerificacionCorreo, anterior_id)
        original.estado, original.fecha_verificacion = Estado.VERIFICADO, e.reloj.ahora
        posterior, _ = crear_solicitud(otra, e)
        posterior_id = posterior.id_verificacion
        otra.commit()
    posterior = repository.buscar_por_id(db, posterior_id, bloquear=True)
    assert posterior.estado == Estado.PENDIENTE
    assert repository.cancelar_pendientes(db, e.trabajador_id) == 1
    assert posterior.estado == Estado.CANCELADO
    # La sincronización no debe modificar en memoria una fila terminal excluida.
    assert anterior.estado == Estado.PENDIENTE
    assert repository.buscar_por_id(db, anterior_id, bloquear=True).estado == Estado.VERIFICADO


@pytest.mark.parametrize("operacion", ["reenviar", "expirar", "bloquear", "compensar"])
def test_auditoria_fallida_revierte_transicion_y_conserva_historial(db, entorno_otp, motor_pruebas, monkeypatch, operacion):
    e = entorno_otp
    actor_id = e.actores[RolNombre.EVALUADOR]
    actor = db.get(Usuario, actor_id)
    creada = e.reloj.ahora - timedelta(minutes=11 if operacion == "expirar" else 2)
    registro, codigo = crear_solicitud(db, e, creada=creada,
        intentos=e.settings.EMAIL_VERIFICATION_MAX_ATTEMPTS - 1 if operacion == "bloquear" else 0)
    identifier, intentos, hash_previo = registro.id_verificacion, registro.intentos, registro.codigo_hash
    db.commit()
    original = auditoria_repository.registrar

    def fallar(session, evento):
        evento.accion = None  # NOT NULL real, sin sustituir el flush ni el commit.
        return original(session, evento)

    monkeypatch.setattr(auditoria_repository, "registrar", fallar)
    with pytest.raises(IntegrityError) as error:
        if operacion == "compensar":
            servicio._compensar(db, identifier, actor_id)
        elif operacion == "reenviar":
            servicio.reenviar(db, VerificacionCorreoReenvio(**solicitud(e).model_dump()), actor=actor)
        else:
            incorrecto = SecretStr("999999" if codigo.get_secret_value() != "999999" else "888888")
            servicio.confirmar(db, confirmacion(e, incorrecto), actor=actor)
    assert error.value.orig.args[0] == 1048 and not db.in_transaction()
    with Session(motor_pruebas) as lector:
        actual = lector.get(VerificacionCorreo, identifier)
        assert actual.estado == Estado.PENDIENTE and actual.intentos == intentos
        assert actual.codigo_hash == hash_previo and actual.fecha_verificacion is None
        assert not lector.get(Trabajador, e.trabajador_id).correo_verificado
        assert lector.scalar(select(func.count()).select_from(VerificacionCorreo).where(
            VerificacionCorreo.id_trabajador == e.trabajador_id)) == 1
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.id_usuario == actor_id)) == 0
    assert not e.buzon


def test_fallo_smtp_conserva_cuota_y_cancelacion_auditada(db, entorno_otp, motor_pruebas, monkeypatch):
    e = entorno_otp
    e.settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR = 1
    actor_id = e.actores[RolNombre.EVALUADOR]
    actor = db.get(Usuario, actor_id)

    def rechazar(*args):
        assert not db.in_transaction()
        raise RuntimeError("transporte simulado no disponible")

    monkeypatch.setattr(correo, "enviar_correo", rechazar)
    with pytest.raises(AppError) as error:
        servicio.solicitar(db, solicitud(e), actor=actor)
    assert error.value.code == "CORREO_NO_DISPONIBLE"
    e.reloj.ahora += timedelta(seconds=e.settings.EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS)
    with pytest.raises(AppError) as error:
        servicio.reenviar(db, VerificacionCorreoReenvio(**solicitud(e).model_dump()), actor=actor)
    assert error.value.code == "LIMITE_SOLICITUDES"
    with Session(motor_pruebas) as lector:
        registros = lector.scalars(select(VerificacionCorreo).where(
            VerificacionCorreo.id_trabajador == e.trabajador_id)).all()
        assert len(registros) == 1 and registros[0].estado == Estado.CANCELADO
        acciones = lector.scalars(select(Auditoria.accion).where(
            Auditoria.entidad == "verificacion_correo", Auditoria.id_entidad == registros[0].id_verificacion)).all()
        assert sorted(acciones) == ["CANCELAR_VERIFICACION", "SOLICITAR_VERIFICACION"]
    assert not e.buzon
