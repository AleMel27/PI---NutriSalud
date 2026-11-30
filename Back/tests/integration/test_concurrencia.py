from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.models.empresa import Empresa
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.repositories import empresa_repository, usuario_repository, trabajador_repository
from app.repositories import verificacion_correo_repository
from tests.integration.datos import verificacion


@pytest.mark.parametrize("entidad", ["empresa", "usuario", "trabajador"])
def test_unique_con_dos_transacciones_concurrentes(db, datos, motor_pruebas, entidad):
    id_rol, id_empresa = datos.catalogos.rol, datos.empresa.id_empresa
    nacimiento = datos.trabajador.fecha_nacimiento
    marca = datos.marca
    ruc = str(uuid4().int % 10**11).zfill(11)
    db.commit()
    barrera = Barrier(2)

    def registrar():
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            if entidad == "empresa":
                objeto = Empresa(ruc=ruc, razon_social=f"Carrera {marca}")
                repository = empresa_repository
            elif entidad == "usuario":
                objeto = Usuario(id_rol=id_rol, nombres="Carrera", apellidos="Sintética", correo=f"carrera-{marca}@example.com",
                                 nombre_usuario=f"carrera-{marca}", password_hash="hash-ficticio")
                repository = usuario_repository
            else:
                objeto = Trabajador(id_empresa=id_empresa, tipo_documento="CE", numero_documento=marca[:15],
                                    nombres="Carrera", apellidos="Sintética", fecha_nacimiento=nacimiento,
                                    sexo="F", correo=f"carrera-{marca}@example.com")
                repository = trabajador_repository
            barrera.wait(timeout=5)
            try:
                repository.registrar(session, objeto)
                session.commit()
                return "confirmado"
            except IntegrityError as error:
                session.rollback()
                assert error.orig.args[0] == 1062
                return "duplicado"

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(registrar) for _ in range(2)]
        resultados = [futuro.result(timeout=10) for futuro in futuros]
    assert sorted(resultados) == ["confirmado", "duplicado"]


@pytest.mark.parametrize("finalizar", ["commit", "rollback"])
def test_bloqueo_existente_y_liberacion(db, datos, motor_pruebas, finalizar):
    solicitud = verificacion(db, datos)
    identificador = solicitud.id_verificacion
    db.commit()
    iniciado = Event()

    def intentar_bloquear():
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            iniciado.set()
            try:
                verificacion_correo_repository.buscar_por_id(session, identificador, bloquear=True)
                return "adquirido"
            except OperationalError as error:
                session.rollback()
                assert error.orig.args[0] == 1205
                return "espera_agotada"

    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as titular:
        assert verificacion_correo_repository.buscar_por_id(titular, identificador, bloquear=True) is not None
        with ThreadPoolExecutor(max_workers=1) as ejecutor:
            futuro = ejecutor.submit(intentar_bloquear)
            assert iniciado.wait(timeout=5)
            assert futuro.result(timeout=8) == "espera_agotada"
        if finalizar == "commit":
            titular.commit()
        else:
            titular.rollback()
    assert intentar_bloquear() == "adquirido"


def test_visibilidad_y_snapshot_repeatable_read(db, datos, motor_pruebas):
    identificador = datos.empresa.id_empresa
    anterior = datos.empresa.razon_social
    db.commit()
    consulta = select(Empresa.razon_social).where(Empresa.id_empresa == identificador)
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as observador:
        assert observador.scalar(consulta) == anterior
        datos.empresa.razon_social = "Cambio sintético concurrente"
        db.flush()
        assert observador.scalar(consulta) == anterior  # Sin lectura sucia.
        db.commit()
        assert observador.scalar(consulta) == anterior  # Snapshot de la misma transacción.
        observador.rollback()
        assert observador.scalar(consulta) == "Cambio sintético concurrente"
