from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pymysql.err import IntegrityError as MySQLIntegrityError
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.empresa import Empresa
from app.models.rol import Rol
from app.models.usuario import Usuario
from app.schemas.empresa import EmpresaCreate, EmpresaUpdate
from app.schemas.filtros import EmpresaFiltros
from app.schemas.paginacion import PaginacionParams
from app.services import empresa_service as servicio
from app.utils import autorizacion
from tests.unit.datos import EMPRESA, EMPRESA_RESPUESTA, FECHA


@pytest.fixture
def entorno(db, monkeypatch):
    empresa = Empresa(**EMPRESA_RESPUESTA)
    actor = Usuario(id_usuario=9, id_rol=7, activo=True, rol=Rol(id_rol=7, nombre="ADMINISTRADOR"))
    funciones = {"buscar": Mock(return_value=empresa), "ruc": Mock(return_value=None),
                 "actualizar": Mock(), "auditar": Mock(), "buscar_actor": Mock(return_value=actor)}

    def guardar(session, entidad):
        entidad.id_empresa = 2
        entidad.fecha_creacion = entidad.fecha_actualizacion = FECHA
        return entidad

    funciones["registrar"] = Mock(side_effect=guardar)
    monkeypatch.setattr(autorizacion, "inspect", lambda obj, **kw: SimpleNamespace(session=db, persistent=True, identity=(9,)))
    monkeypatch.setattr(autorizacion.usuario_repository, "buscar_para_autorizacion", funciones["buscar_actor"])
    monkeypatch.setattr(servicio.empresa_repository, "buscar_por_id", funciones["buscar"])
    monkeypatch.setattr(servicio.empresa_repository, "buscar_por_ruc", funciones["ruc"])
    monkeypatch.setattr(servicio.empresa_repository, "registrar", funciones["registrar"])
    monkeypatch.setattr(servicio.empresa_repository, "actualizar", funciones["actualizar"])
    monkeypatch.setattr(servicio.auditoria_service, "registrar", funciones["auditar"])
    return SimpleNamespace(empresa=empresa, actor=actor, **funciones)


def test_registro_dto_auditoria_y_commit(db, entorno):
    orden = []
    entorno.auditar.side_effect = lambda *args: orden.append("auditar")
    db.commit.side_effect = lambda: orden.append("commit")
    salida = servicio.registrar(db, EmpresaCreate(**EMPRESA), actor=entorno.actor)
    assert salida.id_empresa == 2 and salida.ruc == EMPRESA["ruc"]
    evento = entorno.auditar.call_args.args[1]
    assert (evento.id_usuario, evento.entidad, evento.accion, evento.id_entidad) == (9, "empresa", "REGISTRAR", 2)
    assert evento.detalle == {"campos": list(EmpresaCreate.model_fields)}
    assert EMPRESA["ruc"] not in evento.model_dump_json()
    assert orden == ["auditar", "commit"]
    db.rollback.assert_not_called()
    db.close.assert_not_called()


@pytest.mark.parametrize("por", ["id", "ruc"])
@pytest.mark.parametrize("existe", [True, False])
def test_consulta(db, entorno, por, existe):
    entorno.buscar.return_value = entorno.ruc.return_value = entorno.empresa if existe else None
    funcion = servicio.buscar_por_id if por == "id" else servicio.buscar_por_ruc
    if existe:
        assert funcion(db, 1 if por == "id" else EMPRESA["ruc"]).id_empresa == 1
    else:
        with pytest.raises(AppError) as error:
            funcion(db, 1 if por == "id" else EMPRESA["ruc"])
        assert (error.value.status_code, error.value.code) == (404, "EMPRESA_NO_ENCONTRADA")
    db.commit.assert_not_called()


@pytest.mark.parametrize("vacia", [False, True])
def test_listado_filtros_y_paginacion(db, entorno, monkeypatch, vacia):
    listar = Mock(return_value=[] if vacia else [entorno.empresa])
    contar = Mock(return_value=0 if vacia else 11)
    monkeypatch.setattr(servicio.empresa_repository, "listar", listar)
    monkeypatch.setattr(servicio.empresa_repository, "contar", contar)
    salida = servicio.listar(db, EmpresaFiltros(busqueda="50%_/", activo=False), PaginacionParams(page=2, size=10))
    listar.assert_called_once_with(db, busqueda="50%_/", activo=False, offset=10, limit=10)
    contar.assert_called_once_with(db, busqueda="50%_/", activo=False)
    assert salida.page == 2 and salida.total_pages == (0 if vacia else 2)
    assert len(salida.items) == (0 if vacia else 1)
    db.commit.assert_not_called()


def test_actualizacion_parcial_y_nulabilidad(db, entorno):
    entorno.empresa.telefono = "555"
    salida = servicio.actualizar(db, 1, EmpresaUpdate(razon_social="Nueva", telefono=None), actor=entorno.actor)
    assert salida.razon_social == "Nueva" and salida.telefono is None
    assert salida.ruc == EMPRESA["ruc"] and salida.activo
    assert entorno.auditar.call_args.args[1].detalle == {"campos": ["razon_social", "telefono"]}
    entorno.buscar.assert_called_once_with(db, 1, bloquear=True)
    db.commit.assert_called_once()


@pytest.mark.parametrize("datos", [{}, {"razon_social": EMPRESA["razon_social"]}, {"activo": True}])
def test_sin_cambios_no_audita_y_libera_locks(db, entorno, datos):
    salida = servicio.actualizar(db, 1, EmpresaUpdate(**datos), actor=entorno.actor)
    assert salida.id_empresa == 1
    entorno.actualizar.assert_not_called()
    entorno.auditar.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_campos_permitidos_y_cambio_ruc(db, entorno):
    datos = EmpresaUpdate(ruc=entorno.empresa.ruc, razon_social="Otra", nombre_contacto="Contacto",
                          correo_contacto="contacto@example.com", telefono="123", direccion="Dirección", activo=False)
    salida = servicio.actualizar(db, 1, datos, actor=entorno.actor)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        assert getattr(salida, campo) == valor
    entorno.ruc.assert_not_called()
    db.commit.assert_called_once()


@pytest.mark.parametrize("operacion", ["registrar", "actualizar"])
def test_duplicidad_previa(db, entorno, operacion):
    entorno.ruc.return_value = Empresa(id_empresa=8)
    with pytest.raises(AppError) as error:
        if operacion == "registrar":
            servicio.registrar(db, EmpresaCreate(**EMPRESA), actor=entorno.actor)
        else:
            servicio.actualizar(db, 1, EmpresaUpdate(ruc="20999999999"), actor=entorno.actor)
    assert error.value.status_code == 409
    assert error.value.code == ("RUC_DUPLICADO" if operacion == "registrar" else "RUC_INMUTABLE")
    entorno.actualizar.assert_not_called()
    entorno.auditar.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize("operacion", ["registrar", "actualizar"])
@pytest.mark.parametrize("codigo,indice,conocido", [(1062, "uq_empresa_ruc", True), (1062, "otro", False), (1452, "uq_empresa_ruc", False)])
def test_integridad_identifica_solo_unique_real(db, entorno, operacion, codigo, indice, conocido):
    error_sql = IntegrityError("SQL ficticio", {}, MySQLIntegrityError(codigo, f"Duplicate entry 'ficticio' for key 'empresa.{indice}'"))
    getattr(entorno, operacion).side_effect = error_sql
    with pytest.raises(AppError if conocido else IntegrityError) as error:
        if operacion == "registrar":
            servicio.registrar(db, EmpresaCreate(**EMPRESA), actor=entorno.actor)
        else:
            servicio.actualizar(db, 1, EmpresaUpdate(razon_social="Nueva"), actor=entorno.actor)
    if conocido:
        assert error.value.code == "RUC_DUPLICADO" and error.value.status_code == 409
    else:
        assert error.value is error_sql
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


@pytest.mark.parametrize("argumentos", [(), (1062,), (1062, "sin nombre"), (1062, "valor uq_empresa_ruc for key 'otro'")])
def test_mensajes_incompletos_no_se_traducen(argumentos):
    error = IntegrityError("ficticio", {}, MySQLIntegrityError(*argumentos))
    assert not servicio.es_duplicado(error, "uq_empresa_ruc")


@pytest.mark.parametrize("activo", [True, False])
@pytest.mark.parametrize("igual", [True, False])
def test_estados_y_conflictos(db, entorno, activo, igual):
    entorno.empresa.activo = activo if igual else not activo
    funcion = servicio.activar if activo else servicio.desactivar
    if igual:
        with pytest.raises(AppError) as error:
            funcion(db, 1, actor=entorno.actor)
        assert error.value.code == ("EMPRESA_YA_ACTIVA" if activo else "EMPRESA_INACTIVA")
        db.rollback.assert_called_once()
    else:
        assert funcion(db, 1, actor=entorno.actor).activo is activo
        assert entorno.auditar.call_args.args[1].accion == ("ACTIVAR" if activo else "DESACTIVAR")
        db.commit.assert_called_once()
    db.close.assert_not_called()


@pytest.mark.parametrize("operacion", ["registrar", "actualizar", "activar", "desactivar"])
@pytest.mark.parametrize("rol,activo", [("MEDICO_OCUPACIONAL", True), ("EVALUADOR", True), ("ADMINISTRADOR", False)])
def test_escrituras_no_autorizadas(db, entorno, operacion, rol, activo):
    entorno.actor.rol.nombre, entorno.actor.activo = rol, activo
    argumentos = [db]
    if operacion == "registrar":
        argumentos.append(EmpresaCreate(**EMPRESA))
    else:
        argumentos.append(1)
        if operacion == "actualizar":
            argumentos.append(EmpresaUpdate(razon_social="No permitido"))
    with pytest.raises(AppError) as error:
        getattr(servicio, operacion)(*argumentos, actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (403, "ACCESO_DENEGADO")
    entorno.registrar.assert_not_called()
    entorno.actualizar.assert_not_called()
    entorno.auditar.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize("actor", [None, 5, Usuario(id_usuario=9)])
def test_actor_no_persistente_rechazado(db, monkeypatch, actor):
    # Inspección nativa, sin simular una identidad autenticada.
    with pytest.raises(AppError) as error:
        servicio.registrar(db, EmpresaCreate(**EMPRESA), actor=actor)
    assert error.value.code == "ACCESO_DENEGADO"
    db.rollback.assert_called_once()


def test_actor_de_otra_sesion_rechazado(db, entorno, monkeypatch):
    monkeypatch.setattr(autorizacion, "inspect", lambda *args, **kw: SimpleNamespace(session=Session(), persistent=True))
    with pytest.raises(AppError):
        servicio.registrar(db, EmpresaCreate(**EMPRESA), actor=entorno.actor)
    entorno.buscar_actor.assert_not_called()
    db.rollback.assert_called_once()


def test_actor_ya_no_existe(db, entorno):
    entorno.actor = Usuario(id_usuario=9)
    autorizacion.usuario_repository.buscar_para_autorizacion.return_value = None
    with pytest.raises(AppError) as error:
        servicio.registrar(db, EmpresaCreate(**EMPRESA), actor=entorno.actor)
    assert error.value.code == "ACCESO_DENEGADO"


@pytest.mark.parametrize("operacion", ["registrar", "actualizar", "activar"])
@pytest.mark.parametrize("paso", ["auditar", "commit"])
def test_fallos_no_devuelven_exito(db, entorno, operacion, paso):
    fallo = OperationalError("ficticio", {}, Exception("detalle interno ficticio"))
    if paso == "commit":
        db.commit.side_effect = fallo
    else:
        entorno.auditar.side_effect = fallo
    entorno.empresa.activo = False
    with pytest.raises(OperationalError) as error:
        if operacion == "registrar":
            servicio.registrar(db, EmpresaCreate(**EMPRESA), actor=entorno.actor)
        elif operacion == "actualizar":
            servicio.actualizar(db, 1, EmpresaUpdate(razon_social="Nueva"), actor=entorno.actor)
        else:
            servicio.activar(db, 1, actor=entorno.actor)
    assert error.value is fallo
    db.rollback.assert_called_once()
