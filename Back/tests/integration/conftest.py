from datetime import date, datetime
from threading import Lock
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, event, func, inspect, literal_column, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import Base
from app.models.clasificacion_imc import ClasificacionIMC
from app.models.empresa import Empresa
from app.models.rol import Rol
from app.models.tipo_evaluacion import TipoEvaluacion
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from tests.integration.seguridad import estado_base, url_pruebas, validar_estructura


@pytest.fixture(scope="session")
def motor_pruebas():
    settings = get_settings()
    url = url_pruebas(settings)
    motor = create_engine(
        url, pool_pre_ping=True, hide_parameters=True,
        pool_size=settings.DB_POOL_SIZE, max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT, pool_recycle=settings.DB_POOL_RECYCLE,
        connect_args={"init_command": "SET time_zone = '-05:00'", "connect_timeout": 5,
                      "read_timeout": 5, "write_timeout": 5},
    )
    principal = create_engine(
        settings.database_url, hide_parameters=True,
        connect_args={"init_command": "SET SESSION TRANSACTION READ ONLY", "connect_timeout": 5,
                      "read_timeout": 5, "write_timeout": 5},
    )

    @event.listens_for(principal, "before_cursor_execute")
    def solo_lectura(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().split()[0].upper() not in {"SELECT", "SHOW", "DESCRIBE"}:
            raise RuntimeError("Diagnóstico principal limitado a lectura")

    @event.listens_for(motor, "connect")
    def proteger_conexion(connection, record):
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE()")
            if cursor.fetchone()[0] != "nutrisalud_test_db":
                raise RuntimeError("Conexión rechazada: base seleccionada incorrecta")
            cursor.execute("SET SESSION innodb_lock_wait_timeout = 2")

    creados = {tabla.name: set() for tabla in Base.metadata.sorted_tables}
    mutex = Lock()

    def registrar_creado(session, instancia):
        if session.get_bind() is motor:
            tabla = instancia.__table__
            clave = getattr(instancia, list(tabla.primary_key.columns)[0].name)
            with mutex:
                creados[tabla.name].add(clave)

    try:
        with motor.connect() as connection:
            assert connection.scalar(select(func.database())) == "nutrisalud_test_db"
            validar_estructura(connection)
            zona, charset, aislamiento, modo = connection.execute(select(
                literal_column("@@session.time_zone"), literal_column("@@session.character_set_connection"),
                literal_column("@@session.transaction_isolation"), literal_column("@@session.sql_mode"),
            )).one()
            assert (zona, charset, aislamiento) == ("-05:00", "utf8mb4", "REPEATABLE-READ"), "Configuración de sesión incompatible"
            assert "STRICT_TRANS_TABLES" in modo or "STRICT_ALL_TABLES" in modo, "Se requiere sql_mode estricto"
        # Ambas estructuras se contrastan antes de la primera escritura.
        with principal.connect() as connection:
            validar_estructura(connection)
            assert connection.scalar(select(literal_column("@@session.transaction_read_only"))) == 1
            with motor.connect() as prueba:
                for tabla in Base.metadata.tables:
                    assert inspect(connection).get_check_constraints(tabla) == inspect(prueba).get_check_constraints(tabla), "CHECK diferentes entre bases"
        previo_principal = estado_base(principal)
        previo_pruebas = estado_base(motor)
        event.listen(Session, "pending_to_persistent", registrar_creado)
        try:
            yield motor
        finally:
            event.remove(Session, "pending_to_persistent", registrar_creado)
            with Session(motor, autoflush=False, expire_on_commit=True) as limpieza:
                for tabla in reversed(Base.metadata.sorted_tables):
                    claves = creados[tabla.name]
                    if claves:
                        limpieza.execute(delete(tabla).where(list(tabla.primary_key.columns)[0].in_(claves)))
                limpieza.commit()
            assert estado_base(motor) == previo_pruebas, "La base de pruebas no recuperó su contenido previo"
            assert estado_base(principal) == previo_principal, "El diagnóstico de la base principal cambió"
            assert motor.pool.checkedout() == 0, "Conexiones de pruebas sin liberar"
            print("\nIntegración: limpieza verificada; datos previos y base principal intactos; conexiones prestadas=0")
    except SQLAlchemyError as error:
        pytest.fail(f"MySQL no disponible o configuración incompatible ({type(error).__name__}); detalles omitidos", pytrace=False)
    finally:
        motor.dispose()
        principal.dispose()


@pytest.fixture
def db(motor_pruebas):
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
        try:
            yield session
        finally:
            session.rollback()


def id_catalogo_libre(session, modelo):
    columna = inspect(modelo).primary_key[0]
    ocupados = set(session.scalars(select(columna)))
    for objeto in session.new:
        if isinstance(objeto, modelo):
            ocupados.add(getattr(objeto, columna.name))
    for identificador in range(1, 256):
        if identificador not in ocupados:
            return identificador
    raise RuntimeError("Catálogo TINYINT sin espacio para datos sintéticos")


@pytest.fixture(scope="session")
def catalogos(motor_pruebas):
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
        rol = session.scalar(select(Rol).where(Rol.nombre == "MEDICO_OCUPACIONAL"))
        if rol is None:
            rol = Rol(id_rol=id_catalogo_libre(session, Rol), nombre="MEDICO_OCUPACIONAL", descripcion="Catálogo de prueba")
            session.add(rol)
        tipos = {}
        for codigo in ["IMC", "SALTO_VERTICAL"]:
            tipo = session.scalar(select(TipoEvaluacion).where(TipoEvaluacion.codigo == codigo))
            if tipo is None:
                tipo = TipoEvaluacion(id_tipo_evaluacion=id_catalogo_libre(session, TipoEvaluacion), codigo=codigo, nombre=codigo, descripcion="Catálogo de prueba")
                session.add(tipo)
            tipos[codigo] = tipo
        marca = uuid4().hex[:12]
        clases = []
        for i in range(2):
            clase = ClasificacionIMC(id_clasificacion=id_catalogo_libre(session, ClasificacionIMC),
                                    nombre=f"Prueba {marca} {i}", imc_minimo=10+i, imc_maximo=40+i, orden=i)
            session.add(clase)
            clases.append(clase)
        session.flush()
        ids = SimpleNamespace(rol=rol.id_rol, imc=tipos["IMC"].id_tipo_evaluacion,
                              salto=tipos["SALTO_VERTICAL"].id_tipo_evaluacion,
                              clases=[c.id_clasificacion for c in clases])
        session.commit()
        return ids


@pytest.fixture
def datos(db, catalogos):
    marca = uuid4().hex[:16]
    empresa = Empresa(ruc=str(uuid4().int % 10**11).zfill(11), razon_social=f"Prueba {marca} 50%_/", activo=1)
    usuario = Usuario(id_rol=catalogos.rol, nombres="Persona sintética", apellidos="Prueba",
                      correo=f"{marca}@example.com", nombre_usuario=marca, password_hash="hash-ficticio-no-autenticable")
    db.add_all([empresa, usuario])
    db.flush()
    trabajador = Trabajador(id_empresa=empresa.id_empresa, tipo_documento="PASAPORTE",
                            numero_documento=marca[:15], nombres="Persona sintética", apellidos=marca,
                            fecha_nacimiento=date(1990, 1, 1), sexo="F", correo=f"{marca}@example.com")
    db.add(trabajador)
    db.flush()
    return SimpleNamespace(empresa=empresa, usuario=usuario, trabajador=trabajador,
                           catalogos=catalogos, marca=marca, fecha=datetime(2026, 11, 29, 12))


@pytest.fixture
def consultas(motor_pruebas):
    selects = []

    def contar(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            selects.append(statement)

    event.listen(motor_pruebas, "before_cursor_execute", contar)
    try:
        yield selects
    finally:
        event.remove(motor_pruebas, "before_cursor_execute", contar)
