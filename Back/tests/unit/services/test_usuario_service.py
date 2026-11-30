from unittest.mock import Mock

import pytest
from pymysql.err import IntegrityError as MySQLIntegrityError
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.exceptions import AppError
from app.models.rol import Rol
from app.models.usuario import Usuario
from app.schemas.filtros import UsuarioFiltros
from app.schemas.paginacion import PaginacionParams
from app.schemas.usuario import UsuarioCreate, UsuarioUpdate
from app.services import usuario_service as servicio
from tests.unit.datos import FECHA, USUARIO


@pytest.fixture
def dependencias(monkeypatch, usuario):
    def guardar(session, entidad):
        entidad.id_usuario = 2
        entidad.fecha_creacion = FECHA
        entidad.fecha_actualizacion = FECHA
        return entidad

    funciones = {
        "buscar": Mock(return_value=usuario), "rol": Mock(return_value=Rol(id_rol=1, nombre="MEDICO_OCUPACIONAL", descripcion=None)),
        "username": Mock(return_value=None), "correo": Mock(return_value=None),
        "registrar": Mock(side_effect=guardar), "actualizar": Mock(),
        "auditar": Mock(), "hash": Mock(return_value="hash-nuevo-ficticio"),
    }
    monkeypatch.setattr(servicio.usuario_repository, "buscar_por_id", funciones["buscar"])
    monkeypatch.setattr(servicio.rol_repository, "buscar_por_id", funciones["rol"])
    monkeypatch.setattr(servicio.usuario_repository, "buscar_por_nombre_usuario", funciones["username"])
    monkeypatch.setattr(servicio.usuario_repository, "buscar_por_correo", funciones["correo"])
    monkeypatch.setattr(servicio.usuario_repository, "registrar", funciones["registrar"])
    monkeypatch.setattr(servicio.usuario_repository, "actualizar", funciones["actualizar"])
    monkeypatch.setattr(servicio.auditoria_service, "registrar", funciones["auditar"])
    monkeypatch.setattr(servicio.security, "hash_password", funciones["hash"])
    return funciones


def test_registrar_hash_dto_y_auditoria_antes_de_commit(db, usuario, dependencias):
    datos = UsuarioCreate(**USUARIO, password="abcdef")
    orden = []
    dependencias["auditar"].side_effect = lambda *args: orden.append("auditoria")
    db.commit.side_effect = lambda: orden.append("commit")
    respuesta = servicio.registrar(db, datos, actor=usuario)
    entidad = dependencias["registrar"].call_args.args[1]
    assert entidad.password_hash == "hash-nuevo-ficticio"
    assert entidad.nombre_usuario == datos.nombre_usuario
    assert respuesta.id_usuario == 2
    assert orden == ["auditoria", "commit"]
    assert "password" not in respuesta.model_dump_json()
    dependencias["hash"].assert_called_once_with(datos.password)
    db.rollback.assert_not_called()
    db.close.assert_not_called()


@pytest.mark.parametrize("campo,codigo", [("rol", "ROL_NO_ENCONTRADO"), ("username", "USUARIO_DUPLICADO"), ("correo", "CORREO_DUPLICADO")])
def test_rechazo_previo_a_registrar(db, usuario, dependencias, campo, codigo):
    dependencias[campo].return_value = None if campo == "rol" else Usuario(id_usuario=3)
    with pytest.raises(AppError) as error:
        servicio.registrar(db, UsuarioCreate(**USUARIO, password="abcdef"), actor=usuario)
    assert error.value.code == codigo
    assert error.value.status_code == (404 if campo == "rol" else 409)
    dependencias["registrar"].assert_not_called()
    dependencias["hash"].assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize("existe", [True, False])
def test_buscar(db, usuario, dependencias, existe):
    dependencias["buscar"].return_value = usuario if existe else None
    if existe:
        assert servicio.buscar_por_id(db, 1).id_usuario == 1
    else:
        with pytest.raises(AppError) as error:
            servicio.buscar_por_id(db, 1)
        assert error.value.code == "USUARIO_NO_ENCONTRADO"


@pytest.mark.parametrize("vacio", [False, True])
def test_listar_dto_filtros_y_paginacion(db, usuario, monkeypatch, vacio):
    listar = Mock(return_value=[] if vacio else [usuario])
    contar = Mock(return_value=0 if vacio else 21)
    monkeypatch.setattr(servicio.usuario_repository, "listar", listar)
    monkeypatch.setattr(servicio.usuario_repository, "contar", contar)
    salida = servicio.listar(db, UsuarioFiltros(id_rol=1, activo=False), PaginacionParams(page=3, size=10))
    listar.assert_called_once_with(db, id_rol=1, activo=False, offset=20, limit=10)
    contar.assert_called_once_with(db, id_rol=1, activo=False)
    assert salida.total_pages == (0 if vacio else 3)
    assert len(salida.items) == (0 if vacio else 1)
    assert "password" not in salida.model_dump_json()
    db.commit.assert_not_called()


def test_actualizacion_parcial_conserva_omitidos(db, usuario, dependencias):
    correo = usuario.correo
    salida = servicio.actualizar(db, 1, UsuarioUpdate(nombres="Nombre nuevo"), actor=usuario)
    assert salida.nombres == "Nombre nuevo" and salida.correo == correo
    assert usuario.password_hash == "hash-ficticio" and usuario.id_rol == 1
    db.refresh.assert_called_once_with(usuario, with_for_update=True)
    dependencias["username"].assert_not_called()
    dependencias["correo"].assert_not_called()
    db.commit.assert_called_once()


def test_actualizacion_completa_y_exclusion_del_propio_usuario(db, usuario, dependencias):
    dependencias["username"].return_value = usuario
    dependencias["correo"].return_value = usuario
    datos = UsuarioUpdate(id_rol=1, nombre_usuario=usuario.nombre_usuario, correo=usuario.correo,
                          nombres="Modificado", apellidos="Prueba", activo=False)
    salida = servicio.actualizar(db, 1, datos, actor=usuario)
    assert not salida.activo and salida.apellidos == "Prueba"
    assert usuario.rol is dependencias["rol"].return_value
    assert usuario.id_rol == usuario.rol.id_rol


def test_actualizacion_vacia_es_lectura_sin_auditoria(db, usuario, dependencias):
    assert servicio.actualizar(db, 1, UsuarioUpdate(), actor=usuario).id_usuario == 1
    dependencias["actualizar"].assert_not_called()
    dependencias["auditar"].assert_not_called()
    db.refresh.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize("campo,codigo", [("id_rol", "ROL_NO_ENCONTRADO"), ("nombre_usuario", "USUARIO_DUPLICADO"), ("correo", "CORREO_DUPLICADO")])
def test_actualizacion_rechazada(db, usuario, dependencias, campo, codigo):
    datos = {"id_rol": 2, "nombre_usuario": "otro", "correo": "otro@example.com"}
    if campo == "id_rol":
        dependencias["rol"].return_value = None
    elif campo == "nombre_usuario":
        dependencias["username"].return_value = Usuario(id_usuario=3)
    else:
        dependencias["correo"].return_value = Usuario(id_usuario=3)
    with pytest.raises(AppError) as error:
        servicio.actualizar(db, 1, UsuarioUpdate(**{campo: datos[campo]}), actor=usuario)
    assert error.value.code == codigo
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


@pytest.mark.parametrize("activo", [True, False])
def test_cambio_estado_y_conflicto(db, usuario, dependencias, activo):
    operacion = servicio.activar if activo else servicio.desactivar
    usuario.activo = not activo
    assert operacion(db, 1, actor=usuario).activo is activo
    assert dependencias["auditar"].call_args.args[1].accion == ("ACTIVAR" if activo else "DESACTIVAR")
    db.commit.assert_called_once()
    with pytest.raises(AppError) as error:
        operacion(db, 1, actor=usuario)
    assert error.value.code == ("USUARIO_YA_ACTIVO" if activo else "USUARIO_INACTIVO")
    db.rollback.assert_called_once()


@pytest.mark.parametrize("operacion", ["registrar", "actualizar"])
@pytest.mark.parametrize("indice,codigo", [("uq_usuario_nombre_usuario", "USUARIO_DUPLICADO"), ("uq_usuario_correo", "CORREO_DUPLICADO"), ("otro_indice", None)])
def test_unique_conocida_y_desconocida(db, usuario, dependencias, operacion, indice, codigo):
    fallo = IntegrityError("INSERT sintético", {}, MySQLIntegrityError(1062, f"Duplicate entry 'ficticio' for key 'usuario.{indice}'"))
    dependencias[operacion].side_effect = fallo
    datos = UsuarioCreate(**USUARIO, password="abcdef") if operacion == "registrar" else UsuarioUpdate(nombres="Otro")
    with pytest.raises(AppError if codigo else IntegrityError) as error:
        if operacion == "registrar":
            servicio.registrar(db, datos, actor=usuario)
        else:
            servicio.actualizar(db, 1, datos, actor=usuario)
    if codigo:
        assert (error.value.status_code, error.value.code) == (409, codigo)
    else:
        assert error.value is fallo
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


@pytest.mark.parametrize("original", [MySQLIntegrityError(1452, "FK sintética"), MySQLIntegrityError(1062), MySQLIntegrityError(1062, "Duplicate entry 'uq_usuario_correo' for key 'usuario.otro_indice'")])
def test_no_confundir_otras_restricciones_o_entradas_con_nombres_de_indices(original):
    assert servicio._duplicado(IntegrityError("consulta sintética", {}, original)) is None


@pytest.mark.parametrize("operacion", ["registrar", "actualizar", "activar", "desactivar"])
@pytest.mark.parametrize("fallo", ["persistencia", "auditoria", "commit"])
def test_errores_inesperados_hacen_rollback(db, usuario, dependencias, operacion, fallo):
    usuario.activo = operacion != "activar"
    if fallo == "persistencia":
        dependencias["registrar" if operacion == "registrar" else "actualizar"].side_effect = OperationalError("consulta sintética", {}, RuntimeError("fallo ficticio"))
    elif fallo == "auditoria":
        dependencias["auditar"].side_effect = RuntimeError("fallo ficticio")
    else:
        db.commit.side_effect = RuntimeError("fallo ficticio")
    with pytest.raises((RuntimeError, OperationalError)):
        if operacion == "registrar":
            servicio.registrar(db, UsuarioCreate(**USUARIO, password="abcdef"), actor=usuario)
        elif operacion == "actualizar":
            servicio.actualizar(db, 1, UsuarioUpdate(nombres="Otro"), actor=usuario)
        else:
            getattr(servicio, operacion)(db, 1, actor=usuario)
    db.rollback.assert_called_once()
    db.close.assert_not_called()
