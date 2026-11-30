from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import security
from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.rol import Rol
from app.models.usuario import Usuario
from app.repositories import auditoria_repository, rol_repository, usuario_repository
from app.schemas.filtros import UsuarioFiltros
from app.schemas.paginacion import PaginacionParams
from app.schemas.usuario import UsuarioCreate, UsuarioUpdate
from app.services import usuario_service
from tests.integration.conftest import id_catalogo_libre


@pytest.fixture
def entrada(datos):
    return UsuarioCreate(id_rol=datos.catalogos.rol, nombres="Usuario", apellidos="Sintético",
                         correo=f"nuevo-{datos.marca}@example.com", nombre_usuario=f"nuevo-{datos.marca}", password="abcdef")


def test_registro_actualizacion_parcial_y_estados(db, datos, entrada, motor_pruebas):
    creado = usuario_service.registrar(db, entrada, actor=datos.usuario)
    usuario = db.get(Usuario, creado.id_usuario)
    assert security.verify_password("abcdef", usuario.password_hash)
    anterior = usuario.password_hash
    cambiado = usuario_service.actualizar(db, creado.id_usuario, UsuarioUpdate(nombres="Modificado"), actor=datos.usuario)
    assert cambiado.nombres == "Modificado" and cambiado.correo == creado.correo
    assert "password" not in cambiado.model_dump_json()
    usuario_service.desactivar(db, creado.id_usuario, actor=datos.usuario)
    with pytest.raises(AppError) as error:
        usuario_service.desactivar(db, creado.id_usuario, actor=datos.usuario)
    assert error.value.code == "USUARIO_INACTIVO"
    assert usuario_service.activar(db, creado.id_usuario, actor=datos.usuario).activo
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        assert lector.get(Usuario, creado.id_usuario).password_hash == anterior
        acciones = lector.scalars(select(Auditoria.accion).where(Auditoria.entidad == "usuario", Auditoria.id_entidad == creado.id_usuario)).all()
        assert sorted(acciones) == ["ACTIVAR", "ACTUALIZAR", "DESACTIVAR", "REGISTRAR"]
        for detalle in lector.scalars(select(Auditoria.detalle).where(Auditoria.entidad == "usuario", Auditoria.id_entidad == creado.id_usuario)):
            assert "password" not in str(detalle) and "abcdef" not in str(detalle)


def test_cambio_de_rol_con_relacion_anterior_cargada(db, datos, entrada):
    otro = rol_repository.buscar_por_nombre(db, "EVALUADOR")
    if otro is None:
        otro = Rol(id_rol=id_catalogo_libre(db, Rol), nombre="EVALUADOR", descripcion="Catálogo de prueba")
        db.add(otro)
        db.flush()
    id_rol = otro.id_rol
    creado = usuario_service.registrar(db, entrada, actor=datos.usuario)
    usuario = db.get(Usuario, creado.id_usuario)
    anterior = usuario.rol
    assert anterior.id_rol != id_rol
    salida = usuario_service.actualizar(db, usuario.id_usuario, UsuarioUpdate(id_rol=id_rol), actor=datos.usuario)
    assert salida.id_rol == id_rol
    assert usuario.id_rol == usuario.rol.id_rol == id_rol


@pytest.mark.parametrize("operacion", ["registrar", "actualizar"])
def test_error_real_de_auditoria_revierte_usuario(db, datos, entrada, monkeypatch, motor_pruebas, operacion):
    if operacion == "actualizar":
        existente = usuario_service.registrar(db, entrada, actor=datos.usuario)
        identificador = existente.id_usuario
    else:
        db.commit()
        identificador = None
    original = auditoria_repository.registrar
    intentados = []

    def auditar_invalido(session, evento):
        intentados.append(evento.id_entidad)
        evento.accion = None
        return original(session, evento)

    monkeypatch.setattr(auditoria_repository, "registrar", auditar_invalido)
    with pytest.raises(IntegrityError) as error:
        if operacion == "registrar":
            usuario_service.registrar(db, entrada, actor=datos.usuario)
        else:
            usuario_service.actualizar(db, identificador, UsuarioUpdate(nombres="No debe persistir"), actor=datos.usuario)
    assert error.value.orig.args[0] == 1048
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        if operacion == "registrar":
            assert lector.get(Usuario, intentados[0]) is None
            assert lector.scalar(select(func.count()).select_from(Auditoria).where(
                Auditoria.entidad == "usuario", Auditoria.id_entidad == intentados[0],
            )) == 0
        else:
            assert lector.get(Usuario, identificador).nombres == entrada.nombres
            assert lector.scalar(select(func.count()).select_from(Auditoria).where(
                Auditoria.accion == "ACTUALIZAR", Auditoria.id_entidad == identificador,
            )) == 0


@pytest.mark.parametrize("colision,codigo", [("username", "USUARIO_DUPLICADO"), ("correo", "CORREO_DUPLICADO")])
def test_unique_concurrente_traducida_sin_confirmacion_parcial(db, datos, entrada, motor_pruebas, monkeypatch, colision, codigo):
    actor_id = datos.usuario.id_usuario
    db.commit()
    barrera = Barrier(2)
    buscar = usuario_repository.buscar_por_correo

    def buscar_y_sincronizar(session, correo):
        encontrado = buscar(session, correo)
        barrera.wait(timeout=5)
        return encontrado

    monkeypatch.setattr(usuario_repository, "buscar_por_correo", buscar_y_sincronizar)

    def registrar(numero):
        nombre = entrada.nombre_usuario if colision == "username" else f"{entrada.nombre_usuario}-{numero}"
        correo = str(entrada.correo) if colision == "correo" else f"{numero}-{entrada.correo}"
        request = UsuarioCreate(id_rol=entrada.id_rol, nombres=entrada.nombres, apellidos=entrada.apellidos,
                                nombre_usuario=nombre, correo=correo, password="abcdef")
        with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as session:
            actor = session.get(Usuario, actor_id)
            try:
                resultado = usuario_service.registrar(session, request, actor=actor)
                return "confirmado", resultado.id_usuario
            except AppError as error:
                assert (error.status_code, error.code) == (409, codigo)
                return "duplicado", None

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        futuros = [ejecutor.submit(registrar, i) for i in range(2)]
        resultados = [futuro.result(timeout=15) for futuro in futuros]
    assert sorted(estado for estado, _ in resultados) == ["confirmado", "duplicado"]
    id_creado = next(identifier for estado, identifier in resultados if estado == "confirmado")
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as lector:
        assert lector.get(Usuario, id_creado) is not None
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(
            Auditoria.accion == "REGISTRAR", Auditoria.entidad == "usuario", Auditoria.id_entidad == id_creado,
        )) == 1


@pytest.mark.parametrize("cantidad", [1, 10, 50])
def test_listado_service_dos_select_sin_hash_ni_n_mas_uno(db, datos, motor_pruebas, consultas, cantidad):
    for i in range(cantidad - 1):
        db.add(Usuario(id_rol=datos.catalogos.rol, nombres="Lista", apellidos="Sintética",
                       nombre_usuario=f"lista-{datos.marca}-{i}", correo=f"lista-{datos.marca}-{i}@example.com", password_hash="hash-ficticio"))
    db.commit()
    consultas.clear()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        salida = usuario_service.listar(nueva, UsuarioFiltros(id_rol=datos.catalogos.rol), PaginacionParams(size=cantidad))
        assert len(salida.items) == cantidad
        assert salida.total >= cantidad and len(consultas) == 2
        assert "password_hash" not in consultas[0].lower()
    assert "password" not in salida.model_dump_json()
    assert len(consultas) == 2
