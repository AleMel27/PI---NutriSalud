from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.empresa import Empresa
from app.models.enums import RolNombre
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import empresa_repository, trabajador_repository
from app.schemas.trabajador import TrabajadorUpdate
from app.services import empresa_service as empresas, trabajador_service as trabajadores
from tests.integration.et_datos import actores_et, entrada_empresa, entrada_trabajador, roles_rbac


@pytest.mark.parametrize("entidad", ["empresa", "trabajador"])
def test_unique_concurrente_service_sin_auditoria_parcial(db, datos, actores_et, motor_pruebas, monkeypatch, entidad):
    entrada = entrada_empresa() if entidad == "empresa" else entrada_trabajador(datos.empresa.id_empresa)
    otra_empresa = Empresa(**entrada_empresa().model_dump())
    db.add(otra_empresa)
    db.flush()
    empresas_ids = [datos.empresa.id_empresa, otra_empresa.id_empresa]
    actor_ids = [actores_et[RolNombre.ADMINISTRADOR], actores_et["otro_admin"]]
    db.commit()
    barrera = Barrier(2)
    repo = empresa_repository if entidad == "empresa" else trabajador_repository
    nombre = "buscar_por_ruc" if entidad == "empresa" else "buscar_por_documento"
    original = getattr(repo, nombre)

    def comprobar(session, *args):
        resultado = original(session, *args)
        assert resultado is None
        barrera.wait(timeout=5)
        return resultado

    monkeypatch.setattr(repo, nombre, comprobar)
    def registrar(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, actor_ids[numero])
            try:
                if entidad == "empresa":
                    salida = empresas.registrar(session, entrada, actor=actor)
                    return "ok", salida.id_empresa
                request = entrada.model_copy(update={"id_empresa": empresas_ids[numero]})
                salida = trabajadores.registrar(session, request, actor=actor)
                return "ok", salida.id_trabajador
            except AppError as error:
                assert (error.status_code, error.code) == (409, "RUC_DUPLICADO" if entidad == "empresa" else "DOCUMENTO_DUPLICADO")
                assert not session.in_transaction()
                return "duplicado", None

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(registrar, i) for i in range(2)]
        resultados = [f.result(timeout=15) for f in futuros]
    assert sorted(estado for estado, _ in resultados) == ["duplicado", "ok"]
    identifier = next(identifier for estado, identifier in resultados if estado == "ok")
    with Session(motor_pruebas) as lector:
        assert lector.get(Empresa if entidad == "empresa" else Trabajador, identifier) is not None
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == entidad, Auditoria.id_entidad == identifier,
        )) == 1


@pytest.mark.parametrize("primera", ["registro", "desactivacion"])
def test_empresa_y_registro_respetan_orden_transaccional(db, datos, actores_et, motor_pruebas, monkeypatch, primera):
    empresa_id = datos.empresa.id_empresa
    entrada = entrada_trabajador(empresa_id)
    actores = dict(actores_et)
    db.commit()
    bloqueada, segundo_intenta, liberar = Event(), Event(), Event()
    original = empresa_repository.buscar_por_id

    def bloquear(session, identifier, **kwargs):
        if kwargs.get("bloquear") and session.info.get("turno") == "segundo":
            segundo_intenta.set()
        resultado = original(session, identifier, **kwargs)
        if kwargs.get("bloquear") and session.info.get("turno") == "primero":
            bloqueada.set()
            assert liberar.wait(timeout=5)
        return resultado

    monkeypatch.setattr(empresa_repository, "buscar_por_id", bloquear)
    def operar(operacion, turno):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True, info={"turno": turno}) as session:
            rol = RolNombre.EVALUADOR if operacion == "registro" else RolNombre.ADMINISTRADOR
            actor = session.get(Usuario, actores[rol])
            try:
                if operacion == "registro":
                    return trabajadores.registrar(session, entrada, actor=actor).id_trabajador
                empresas.desactivar(session, empresa_id, actor=actor)
                return "desactivada"
            except AppError as error:
                assert error.code == "EMPRESA_INACTIVA" and operacion == "registro"
                assert not session.in_transaction()
                return "rechazado"

    segunda = "desactivacion" if primera == "registro" else "registro"
    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        uno = ejecutor.submit(operar, primera, "primero")
        try:
            assert bloqueada.wait(timeout=5)
            dos = ejecutor.submit(operar, segunda, "segundo")
            assert segundo_intenta.wait(timeout=5)
        finally:
            liberar.set()
        resultados = [uno.result(timeout=15), dos.result(timeout=15)]
    with Session(motor_pruebas) as lector:
        assert not lector.get(Empresa, empresa_id).activo
        creado = lector.scalar(select(Trabajador).where(Trabajador.tipo_documento == entrada.tipo_documento,
                                                       Trabajador.numero_documento == entrada.numero_documento))
        if primera == "registro":
            assert creado is not None and creado.activo and isinstance(resultados[0], int)
            assert lector.scalar(select(func.count()).select_from(Auditoria).where(
                Auditoria.entidad == "trabajador", Auditoria.id_entidad == creado.id_trabajador,
            )) == 1
        else:
            assert creado is None and resultados[1] == "rechazado"
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == "empresa", Auditoria.id_entidad == empresa_id, Auditoria.accion == "DESACTIVAR",
        )) == 1


def test_correos_concurrentes_releen_estado_y_conservan_campos(db, datos, actores_et, motor_pruebas, monkeypatch):
    empresa_id, trabajador_id = datos.empresa.id_empresa, datos.trabajador.id_trabajador
    anterior = datos.trabajador.correo
    solicitudes = []
    for correo in [anterior, "intermedio@example.com"]:
        solicitud = VerificacionCorreo(id_trabajador=trabajador_id, correo_destino=correo, codigo_hash="a" * 64,
            estado="PENDIENTE", fecha_creacion=datos.fecha, fecha_expiracion=datos.fecha + timedelta(minutes=10))
        db.add(solicitud)
        solicitudes.append(solicitud)
    db.flush()
    ids = [s.id_verificacion for s in solicitudes]
    actor_ids = [actores_et[RolNombre.EVALUADOR], actores_et[RolNombre.ADMINISTRADOR]]
    db.commit()
    bloqueada, segundo_intenta, liberar = Event(), Event(), Event()
    original = empresa_repository.buscar_por_id
    def bloquear(session, identifier, **kwargs):
        if kwargs.get("bloquear") and session.info.get("numero") == 1:
            segundo_intenta.set()
        resultado = original(session, identifier, **kwargs)
        if kwargs.get("bloquear") and session.info.get("numero") == 0:
            bloqueada.set()
            assert liberar.wait(timeout=5)
        return resultado
    monkeypatch.setattr(empresa_repository, "buscar_por_id", bloquear)

    def cambiar(numero):
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True, info={"numero": numero}) as session:
            actor = session.get(Usuario, actor_ids[numero])
            # Ambos parten de atributos anteriores; la lectura bloqueante debe reemplazarlos.
            trabajador = session.get(Trabajador, trabajador_id)
            assert trabajador.correo == anterior
            request = TrabajadorUpdate(correo="intermedio@example.com", nombres="Primera edición") if numero == 0 else TrabajadorUpdate(correo="final@example.com", cargo="Segunda edición")
            return trabajadores.actualizar(session, trabajador_id, request, actor=actor)

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        uno = ejecutor.submit(cambiar, 0)
        try:
            assert bloqueada.wait(timeout=5)
            dos = ejecutor.submit(cambiar, 1)
            assert segundo_intenta.wait(timeout=5)
        finally:
            liberar.set()
        salida_uno, salida_dos = uno.result(timeout=15), dos.result(timeout=15)
    assert salida_uno.correo == "intermedio@example.com" and salida_dos.correo == "final@example.com"
    assert salida_dos.nombres == "Primera edición" and salida_dos.cargo == "Segunda edición"
    with Session(motor_pruebas) as lector:
        trabajador = lector.get(Trabajador, trabajador_id)
        assert trabajador.correo == "final@example.com" and not trabajador.correo_verificado
        assert trabajador.id_empresa == empresa_id
        assert all(lector.get(VerificacionCorreo, identifier).estado == "CANCELADO" for identifier in ids)
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.entidad == "trabajador", Auditoria.id_entidad == trabajador_id,
        )) == 2
