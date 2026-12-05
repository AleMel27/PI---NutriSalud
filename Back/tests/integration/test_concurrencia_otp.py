from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event, local
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.enums import EstadoVerificacionCorreo as Estado, RolNombre
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import empresa_repository
from app.schemas.trabajador import TrabajadorUpdate
from app.services import verificacion_correo_service as servicio, trabajador_service
from app.utils import otp
from tests.integration.otp_datos import entorno_otp, actores_et, roles_rbac, solicitud, confirmacion, crear_solicitud


@pytest.fixture
def orden_bloqueos(monkeypatch):
    orden = SimpleNamespace(bloqueada=Event(), segundo=Event(), liberar=Event())
    original = empresa_repository.buscar_por_id
    def bloquear(session, identifier, **kwargs):
        if kwargs.get("bloquear") and session.info.get("turno") == 1:
            orden.segundo.set()
        resultado = original(session, identifier, **kwargs)
        if kwargs.get("bloquear") and session.info.get("turno") == 0:
            orden.bloqueada.set()
            assert orden.liberar.wait(timeout=5)
        return resultado
    monkeypatch.setattr(empresa_repository, "buscar_por_id", bloquear)
    return orden


def ejecutar_en_orden(operar, orden):
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        primero = ejecutor.submit(operar, 0)
        try:
            assert orden.bloqueada.wait(timeout=5)
            segundo = ejecutor.submit(operar, 1)
            assert orden.segundo.wait(timeout=5)
        finally:
            orden.liberar.set()
        return primero.result(timeout=15), segundo.result(timeout=15)


def test_solicitudes_simultaneas_no_eluden_intervalo(db, entorno_otp, motor_pruebas):
    e = entorno_otp
    barrera = Barrier(2)
    actores = [e.actores[RolNombre.EVALUADOR], e.actores[RolNombre.ADMINISTRADOR]]
    def pedir(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, actores[numero])
            session.get(Trabajador, e.trabajador_id)
            barrera.wait(timeout=5)
            try:
                return servicio.solicitar(session, solicitud(e), actor=actor).estado
            except AppError as error:
                assert (error.status_code, error.code) == (429, "REENVIO_PREMATURO")
                assert not session.in_transaction()
                return error.code
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(pedir, i) for i in range(2)]
        resultados = [f.result(timeout=15) for f in futuros]
    assert sorted(resultados) == [Estado.PENDIENTE, "REENVIO_PREMATURO"]
    with Session(motor_pruebas) as lector:
        assert lector.scalar(select(func.count()).select_from(VerificacionCorreo).where(
            VerificacionCorreo.id_trabajador == e.trabajador_id)) == 1
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == "verificacion_correo", Auditoria.accion == "SOLICITAR_VERIFICACION",
            Auditoria.id_usuario.in_(actores))) == 1
    assert len(e.buzon) == 1


@pytest.mark.parametrize("correctos", [True, False])
def test_confirmaciones_concurrentes_no_duplican_consumo_ni_pierden_intentos(db, entorno_otp, motor_pruebas, correctos):
    e = entorno_otp
    registro, codigo = crear_solicitud(db, e, intentos=0 if correctos else e.settings.EMAIL_VERIFICATION_MAX_ATTEMPTS - 2)
    identifier = registro.id_verificacion
    db.commit()
    if not correctos:
        codigo = SecretStr("999999" if codigo.get_secret_value() != "999999" else "888888")
    barrera = Barrier(2)
    actores = [e.actores[RolNombre.EVALUADOR], e.actores[RolNombre.ADMINISTRADOR]]
    def confirmar(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, actores[numero])
            session.get(Trabajador, e.trabajador_id)
            session.get(VerificacionCorreo, identifier)
            barrera.wait(timeout=5)
            try:
                return servicio.confirmar(session, confirmacion(e, codigo), actor=actor).estado
            except AppError as error:
                assert not session.in_transaction()
                return error.code
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(confirmar, i) for i in range(2)]
        resultados = [f.result(timeout=15) for f in futuros]
    with Session(motor_pruebas) as lector:
        actual = lector.get(VerificacionCorreo, identifier)
        if correctos:
            assert sorted(resultados) == ["CODIGO_UTILIZADO", Estado.VERIFICADO]
            assert actual.estado == Estado.VERIFICADO and actual.intentos == 0
            assert lector.get(Trabajador, e.trabajador_id).correo_verificado
            assert lector.scalar(select(func.count()).select_from(Auditoria).where(
                Auditoria.entidad == "verificacion_correo", Auditoria.id_entidad == identifier,
                Auditoria.accion == "CONFIRMAR_VERIFICACION")) == 1
        else:
            assert sorted(resultados) == ["CODIGO_INCORRECTO", "LIMITE_INTENTOS"]
            assert actual.estado == Estado.BLOQUEADO and actual.intentos == e.settings.EMAIL_VERIFICATION_MAX_ATTEMPTS
            assert not lector.get(Trabajador, e.trabajador_id).correo_verificado
            acciones = lector.scalars(select(Auditoria.accion).where(
                Auditoria.entidad == "verificacion_correo", Auditoria.id_entidad == identifier)).all()
            assert sorted(acciones) == ["BLOQUEAR_VERIFICACION", "INTENTAR_VERIFICACION"]


@pytest.mark.parametrize("primero", ["confirmar", "correo"])
def test_confirmacion_y_cambio_correo_comparten_coordinacion(db, entorno_otp, motor_pruebas, orden_bloqueos, primero):
    e = entorno_otp
    registro, codigo = crear_solicitud(db, e)
    identifier = registro.id_verificacion
    db.commit()
    actores = [e.actores[RolNombre.EVALUADOR], e.actores[RolNombre.ADMINISTRADOR]]
    operaciones = [primero, "correo" if primero == "confirmar" else "confirmar"]
    def operar(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True, info={"turno": numero}) as session:
            actor = session.get(Usuario, actores[numero])
            session.get(Trabajador, e.trabajador_id)
            try:
                if operaciones[numero] == "correo":
                    trabajador_service.actualizar(session, e.trabajador_id, TrabajadorUpdate(correo="nuevo@example.com"), actor=actor)
                    return "correo"
                return servicio.confirmar(session, confirmacion(e, codigo), actor=actor).estado
            except AppError as error:
                assert error.code == "CORREO_MODIFICADO" and operaciones[numero] == "confirmar"
                return error.code
    resultados = ejecutar_en_orden(operar, orden_bloqueos)
    with Session(motor_pruebas) as lector:
        trabajador = lector.get(Trabajador, e.trabajador_id)
        assert trabajador.correo == "nuevo@example.com" and not trabajador.correo_verificado
        assert trabajador.fecha_verificacion_correo is None
        registro = lector.get(VerificacionCorreo, identifier)
        if primero == "confirmar":
            assert resultados == (Estado.VERIFICADO, "correo")
            assert registro.estado == Estado.VERIFICADO
        else:
            assert resultados == ("correo", "CORREO_MODIFICADO")
            assert registro.estado == Estado.CANCELADO
        confirmaciones = lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == "verificacion_correo", Auditoria.id_entidad == identifier,
            Auditoria.accion == "CONFIRMAR_VERIFICACION"))
        assert confirmaciones == (1 if primero == "confirmar" else 0)


@pytest.mark.parametrize("primero", ["confirmar", "reenviar"])
def test_reenvio_y_confirmacion_no_reactivan_solicitudes_canceladas(db, entorno_otp, motor_pruebas, monkeypatch, orden_bloqueos, primero):
    e = entorno_otp
    registro, codigo = crear_solicitud(db, e, creada=e.reloj.ahora - timedelta(seconds=e.settings.EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS),
                                      codigo=SecretStr("012345"))
    identifier = registro.id_verificacion
    db.commit()
    monkeypatch.setattr(otp, "generar_codigo", lambda: SecretStr("987654"))
    actores = [e.actores[RolNombre.EVALUADOR], e.actores[RolNombre.ADMINISTRADOR]]
    operaciones = [primero, "reenviar" if primero == "confirmar" else "confirmar"]
    def operar(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True, info={"turno": numero}) as session:
            actor = session.get(Usuario, actores[numero])
            session.get(Trabajador, e.trabajador_id)
            try:
                if operaciones[numero] == "reenviar":
                    return servicio.reenviar(session, solicitud(e), actor=actor).estado
                return servicio.confirmar(session, confirmacion(e, codigo), actor=actor).estado
            except AppError as error:
                return error.code
    resultados = ejecutar_en_orden(operar, orden_bloqueos)
    with Session(motor_pruebas) as lector:
        registros = lector.scalars(select(VerificacionCorreo).where(
            VerificacionCorreo.id_trabajador == e.trabajador_id).order_by(VerificacionCorreo.id_verificacion)).all()
        if primero == "confirmar":
            assert resultados == (Estado.VERIFICADO, "CORREO_YA_VERIFICADO")
            assert len(registros) == 1 and registros[0].estado == Estado.VERIFICADO
        else:
            assert resultados == (Estado.PENDIENTE, "CODIGO_INCORRECTO")
            assert len(registros) == 2 and registros[0].estado == Estado.CANCELADO
            assert registros[1].estado == Estado.PENDIENTE and registros[1].intentos == 1
            assert not lector.get(Trabajador, e.trabajador_id).correo_verificado
        assert registros[0].id_verificacion == identifier


def test_limite_horario_usa_lectura_actual_tras_snapshot_anterior(db, entorno_otp, motor_pruebas, monkeypatch, orden_bloqueos):
    e = entorno_otp
    maximo = e.settings.EMAIL_VERIFICATION_MAX_REQUESTS_PER_HOUR
    for numero in range(maximo - 1):
        crear_solicitud(db, e, creada=e.reloj.ahora - timedelta(minutes=numero + 2), estado=Estado.CANCELADO,
                        correo_destino="anterior@example.com")
    db.commit()
    reloj = local()
    original_ahora = servicio.ahora_peru
    monkeypatch.setattr(servicio, "ahora_peru", lambda: original_ahora() + timedelta(seconds=getattr(reloj, "desplazamiento", 0)))
    actores = [e.actores[RolNombre.EVALUADOR], e.actores[RolNombre.ADMINISTRADOR]]
    def operar(numero):
        reloj.desplazamiento = numero * e.settings.EMAIL_VERIFICATION_RESEND_INTERVAL_SECONDS
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True, info={"turno": numero}) as session:
            actor = session.get(Usuario, actores[numero])
            assert session.scalar(select(func.count()).select_from(VerificacionCorreo).where(
                VerificacionCorreo.id_trabajador == e.trabajador_id)) == maximo - 1
            try:
                return servicio.solicitar(session, solicitud(e), actor=actor).estado
            except AppError as error:
                assert error.status_code == 429 and error.code == "LIMITE_SOLICITUDES"
                return error.code
    assert ejecutar_en_orden(operar, orden_bloqueos) == (Estado.PENDIENTE, "LIMITE_SOLICITUDES")
    with Session(motor_pruebas) as lector:
        assert lector.scalar(select(func.count()).select_from(VerificacionCorreo).where(
            VerificacionCorreo.id_trabajador == e.trabajador_id)) == maximo
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == "verificacion_correo", Auditoria.accion == "SOLICITAR_VERIFICACION",
            Auditoria.id_usuario.in_(actores))) == 1
    assert len(e.buzon) == 1
