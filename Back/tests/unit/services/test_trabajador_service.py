from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pymysql.err import IntegrityError as MySQLIntegrityError
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.exceptions import AppError
from app.models.empresa import Empresa
from app.models.rol import Rol
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.schemas.filtros import TrabajadorFiltros
from app.schemas.paginacion import PaginacionParams
from app.schemas.trabajador import TrabajadorCreate, TrabajadorResponse, TrabajadorUpdate
from app.services import trabajador_service as servicio
from app.utils import autorizacion
from tests.unit.datos import EMPRESA_RESPUESTA, FECHA, TRABAJADOR, TRABAJADOR_RESPUESTA


@pytest.fixture
def entorno(db, monkeypatch):
    trabajador = Trabajador(**dict(TRABAJADOR_RESPUESTA, fecha_nacimiento=date(1990, 1, 1)))
    empresa = Empresa(**EMPRESA_RESPUESTA)
    actor = Usuario(id_usuario=9, id_rol=7, activo=True, rol=Rol(id_rol=7, nombre="ADMINISTRADOR"))
    monkeypatch.setattr(servicio.notificacion_correo_service, "cancelar_por_cambio_correo", Mock(return_value=0))
    funciones = {"buscar": Mock(return_value=trabajador), "documento": Mock(return_value=None),
                 "empresa_buscar": Mock(return_value=empresa), "actualizar": Mock(),
                 "auditar": Mock(), "cancelar": Mock(return_value=2)}

    def guardar(session, entidad):
        entidad.id_trabajador = 2
        entidad.fecha_creacion = entidad.fecha_actualizacion = FECHA
        return entidad

    funciones["registrar"] = Mock(side_effect=guardar)
    monkeypatch.setattr(autorizacion, "inspect", lambda *args, **kw: SimpleNamespace(session=db, persistent=True, identity=(9,)))
    monkeypatch.setattr(autorizacion.usuario_repository, "buscar_para_autorizacion", Mock(return_value=actor))
    monkeypatch.setattr(servicio.trabajador_repository, "buscar_por_id", funciones["buscar"])
    monkeypatch.setattr(servicio.trabajador_repository, "buscar_por_documento", funciones["documento"])
    funciones["correo"] = Mock(return_value=None)
    monkeypatch.setattr(servicio.trabajador_repository, "buscar_por_correo", funciones["correo"])
    monkeypatch.setattr(servicio.empresa_repository, "buscar_por_id", funciones["empresa_buscar"])
    monkeypatch.setattr(servicio.trabajador_repository, "registrar", funciones["registrar"])
    monkeypatch.setattr(servicio.trabajador_repository, "actualizar", funciones["actualizar"])
    monkeypatch.setattr(servicio.verificacion_correo_repository, "cancelar_pendientes", funciones["cancelar"])
    monkeypatch.setattr(servicio.auditoria_service, "registrar", funciones["auditar"])
    return SimpleNamespace(trabajador=trabajador, empresa=empresa, actor=actor, **funciones)


def test_registro_no_verificado_y_auditoria(db, entorno):
    salida = servicio.registrar(db, TrabajadorCreate(**TRABAJADOR), actor=entorno.actor)
    assert salida.id_trabajador == 2 and not salida.correo_verificado and salida.fecha_verificacion_correo is None
    entidad = entorno.registrar.call_args.args[1]
    assert entidad.empresa is entorno.empresa and entidad.id_empresa == entorno.empresa.id_empresa
    evento = entorno.auditar.call_args.args[1]
    assert (evento.entidad, evento.accion, evento.id_usuario) == ("trabajador", "REGISTRAR", 9)
    assert TRABAJADOR["correo"] not in evento.model_dump_json()
    db.commit.assert_called_once()
    db.close.assert_not_called()


@pytest.mark.parametrize("por", ["id", "documento"])
@pytest.mark.parametrize("existe", [False, True])
def test_consultas(db, entorno, por, existe):
    entorno.buscar.return_value = entorno.documento.return_value = entorno.trabajador if existe else None
    funcion, argumentos = (servicio.buscar_por_id, [db, 1]) if por == "id" else (servicio.buscar_por_documento, [db, "DNI", "01234567"])
    if existe:
        assert funcion(*argumentos).id_trabajador == 1
    else:
        with pytest.raises(AppError) as error:
            funcion(*argumentos)
        assert error.value.code == "TRABAJADOR_NO_ENCONTRADO"
    db.commit.assert_not_called()


@pytest.mark.parametrize("vacia", [False, True])
def test_listado_filtros_y_paginacion(db, entorno, monkeypatch, vacia):
    listar = Mock(return_value=[] if vacia else [entorno.trabajador])
    contar = Mock(return_value=0 if vacia else 13)
    monkeypatch.setattr(servicio.trabajador_repository, "listar", listar)
    monkeypatch.setattr(servicio.trabajador_repository, "contar", contar)
    filtros = dict(busqueda="50%_/", id_empresa=1, activo=False, correo_verificado=False)
    salida = servicio.listar(db, TrabajadorFiltros(**filtros), PaginacionParams(page=2, size=10))
    listar.assert_called_once_with(db, **filtros, offset=10, limit=10)
    contar.assert_called_once_with(db, **filtros)
    assert len(salida.items) == (0 if vacia else 1) and salida.total_pages == (0 if vacia else 2)
    db.commit.assert_not_called()


@pytest.mark.parametrize("problema,codigo", [("empresa", "EMPRESA_NO_ENCONTRADA"), ("inactiva", "EMPRESA_INACTIVA"), ("documento", "DOCUMENTO_DUPLICADO")])
def test_rechazo_de_registro(db, entorno, problema, codigo):
    if problema == "empresa":
        entorno.empresa_buscar.return_value = None
    elif problema == "inactiva":
        entorno.empresa.activo = False
    else:
        entorno.documento.return_value = Trabajador(id_trabajador=5)
    with pytest.raises(AppError) as error:
        servicio.registrar(db, TrabajadorCreate(**TRABAJADOR), actor=entorno.actor)
    assert error.value.code == codigo
    entorno.registrar.assert_not_called()
    entorno.auditar.assert_not_called()
    db.rollback.assert_called_once()


def test_actualizar_parcial_nulos_y_omisiones(db, entorno):
    entorno.trabajador.telefono = "555"
    datos = TrabajadorUpdate(nombres="Nueva", apellidos="Prueba", telefono=None, cargo="Analista", area="Área",
                             sexo="M", fecha_nacimiento=date(1988, 1, 1))
    salida = servicio.actualizar(db, 1, datos, actor=entorno.actor)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        assert getattr(salida, campo) == valor
    assert salida.correo == TRABAJADOR["correo"] and salida.numero_documento == TRABAJADOR["numero_documento"]
    assert entorno.trabajador.empresa is entorno.empresa
    assert set(entorno.auditar.call_args.args[1].detalle["campos"]) == datos.model_fields_set
    db.commit.assert_called_once()


@pytest.mark.parametrize("datos", [{}, {"nombres": TRABAJADOR["nombres"]}, {"id_empresa": 1}, {"correo": "persona@EMPRESA.PE"}])
def test_sin_cambios_conserva_verificacion(db, entorno, datos):
    entorno.trabajador.correo_verificado = True
    entorno.trabajador.fecha_verificacion_correo = FECHA
    salida = servicio.actualizar(db, 1, TrabajadorUpdate(**datos), actor=entorno.actor)
    assert salida.correo_verificado and salida.fecha_verificacion_correo == FECHA
    entorno.cancelar.assert_not_called()
    entorno.actualizar.assert_not_called()
    entorno.auditar.assert_not_called()
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_cambio_correo_invalida_y_cancela_el_anterior(db, entorno):
    entorno.trabajador.correo_verificado, entorno.trabajador.fecha_verificacion_correo = True, FECHA
    salida = servicio.actualizar(db, 1, TrabajadorUpdate(correo="nuevo@example.com"), actor=entorno.actor)
    assert salida.correo == "nuevo@example.com" and not salida.correo_verificado and salida.fecha_verificacion_correo is None
    entorno.cancelar.assert_called_once_with(db, 1, TRABAJADOR["correo"])
    assert entorno.auditar.call_args.args[1].detalle == {"campos": ["correo"]}
    db.commit.assert_called_once()


@pytest.mark.parametrize("datos", [{"numero_documento": "11234567"}, {"tipo_documento": "PASAPORTE"}, {"tipo_documento": "CE", "numero_documento": "ABC"}])
def test_documento_compuesto_y_fusion_parcial(db, entorno, datos):
    with pytest.raises(AppError) as error:
        servicio.actualizar(db, 1, TrabajadorUpdate(**datos), actor=entorno.actor)
    assert (error.value.status_code, error.value.code) == (409, "DOCUMENTO_INMUTABLE")
    entorno.actualizar.assert_not_called()
    entorno.auditar.assert_not_called()
    entorno.cancelar.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


def test_documento_del_mismo_trabajador_no_es_duplicado(db, entorno):
    datos = TrabajadorUpdate(tipo_documento=entorno.trabajador.tipo_documento,
                             numero_documento=entorno.trabajador.numero_documento,
                             cargo="Analista")
    salida = servicio.actualizar(db, 1, datos, actor=entorno.actor)
    assert salida.numero_documento == datos.numero_documento
    assert salida.tipo_documento == datos.tipo_documento
    assert salida.cargo == "Analista"
    assert entorno.auditar.call_args.args[1].detalle == {"campos": ["cargo"]}
    db.commit.assert_called_once()


def test_transferencia_pendiente_no_escribe(db, entorno):
    with pytest.raises(AppError) as error:
        servicio.actualizar(db, 1, TrabajadorUpdate(id_empresa=2), actor=entorno.actor)
    assert error.value.code == "ACCESO_DENEGADO"
    entorno.actualizar.assert_not_called()
    entorno.auditar.assert_not_called()
    db.rollback.assert_called_once()


def test_asociacion_cambiada_externamente_no_se_usa_sin_lock(db, entorno):
    original = entorno.trabajador
    entorno.buscar.side_effect = [original, Trabajador(id_trabajador=1, id_empresa=2)]
    with pytest.raises(AppError) as error:
        servicio.actualizar(db, 1, TrabajadorUpdate(nombres="Nueva"), actor=entorno.actor)
    assert error.value.code == "ACCESO_DENEGADO"
    entorno.actualizar.assert_not_called()


@pytest.mark.parametrize("activo", [True, False])
@pytest.mark.parametrize("igual", [True, False])
def test_estados(db, entorno, activo, igual):
    entorno.trabajador.activo = activo if igual else not activo
    funcion = servicio.activar if activo else servicio.desactivar
    if igual:
        with pytest.raises(AppError) as error:
            funcion(db, 1, actor=entorno.actor)
        assert error.value.code == ("TRABAJADOR_YA_ACTIVO" if activo else "TRABAJADOR_INACTIVO")
        db.rollback.assert_called_once()
    else:
        assert funcion(db, 1, actor=entorno.actor).activo is activo
        db.commit.assert_called_once()


@pytest.mark.parametrize("general", [True, False])
def test_no_activar_con_empresa_inactiva(db, entorno, general):
    entorno.trabajador.activo = False
    entorno.empresa.activo = False
    with pytest.raises(AppError) as error:
        if general:
            servicio.actualizar(db, 1, TrabajadorUpdate(activo=True), actor=entorno.actor)
        else:
            servicio.activar(db, 1, actor=entorno.actor)
    assert error.value.code == "EMPRESA_INACTIVA"
    entorno.actualizar.assert_not_called()


@pytest.mark.parametrize("operacion", ["registrar", "actualizar", "activar", "desactivar"])
@pytest.mark.parametrize("rol", ["ADMINISTRADOR", "MEDICO_OCUPACIONAL", "EVALUADOR"])
def test_matriz_provisional(db, entorno, operacion, rol):
    entorno.actor.rol.nombre = rol
    entorno.trabajador.activo = operacion != "activar"
    permitido = rol == "ADMINISTRADOR" or (rol == "EVALUADOR" and operacion in {"registrar", "actualizar"})
    argumentos = [db, TrabajadorCreate(**TRABAJADOR)] if operacion == "registrar" else [db, 1]
    if operacion == "actualizar":
        argumentos.append(TrabajadorUpdate(nombres="Nueva"))
    if permitido:
        getattr(servicio, operacion)(*argumentos, actor=entorno.actor)
        db.commit.assert_called_once()
    else:
        with pytest.raises(AppError) as error:
            getattr(servicio, operacion)(*argumentos, actor=entorno.actor)
        assert error.value.code == "ACCESO_DENEGADO"
        entorno.actualizar.assert_not_called()
        entorno.registrar.assert_not_called()
        db.rollback.assert_called_once()


@pytest.mark.parametrize("activo", [True, False])
def test_evaluador_no_cambia_estado_mediante_update(db, entorno, activo):
    entorno.actor.rol.nombre = "EVALUADOR"
    entorno.trabajador.activo = not activo
    with pytest.raises(AppError) as error:
        servicio.actualizar(db, 1, TrabajadorUpdate(activo=activo), actor=entorno.actor)
    assert error.value.code == "ACCESO_DENEGADO"
    entorno.actualizar.assert_not_called()


@pytest.mark.parametrize("operacion", ["registrar", "actualizar"])
@pytest.mark.parametrize("conocido", [True, False])
def test_unique_conocida_y_errores_ajenos(db, entorno, operacion, conocido):
    indice = "uq_trabajador_documento" if conocido else "otra"
    fallo = IntegrityError("ficticio", {}, MySQLIntegrityError(1062, f"Duplicate entry 'dato' for key 'trabajador.{indice}'"))
    getattr(entorno, operacion).side_effect = fallo
    with pytest.raises(AppError if conocido else IntegrityError) as error:
        if operacion == "registrar":
            servicio.registrar(db, TrabajadorCreate(**TRABAJADOR), actor=entorno.actor)
        else:
            servicio.actualizar(db, 1, TrabajadorUpdate(nombres="Nueva"), actor=entorno.actor)
    if conocido:
        assert error.value.code == "DOCUMENTO_DUPLICADO"
    else:
        assert error.value is fallo
    db.rollback.assert_called_once()


@pytest.mark.parametrize("operacion", ["registrar", "actualizar", "desactivar"])
@pytest.mark.parametrize("paso", ["auditar", "commit"])
def test_rollback_de_operacion_completa(db, entorno, operacion, paso):
    fallo = OperationalError("ficticio", {}, Exception("dato sensible ficticio"))
    if paso == "auditar":
        entorno.auditar.side_effect = fallo
    else:
        db.commit.side_effect = fallo
    with pytest.raises(OperationalError) as error:
        if operacion == "registrar":
            servicio.registrar(db, TrabajadorCreate(**TRABAJADOR), actor=entorno.actor)
        elif operacion == "actualizar":
            servicio.actualizar(db, 1, TrabajadorUpdate(correo="nuevo@example.com"), actor=entorno.actor)
        else:
            servicio.desactivar(db, 1, actor=entorno.actor)
    assert error.value is fallo
    db.rollback.assert_called_once()
    db.close.assert_not_called()


@pytest.mark.parametrize("edicion", [False, True])
def test_correo_duplicado_previo(db, entorno, edicion):
    entorno.correo.return_value = Trabajador(id_trabajador=99, activo=False)
    with pytest.raises(AppError) as exc:
        if edicion:
            servicio.actualizar(db, 1, TrabajadorUpdate(correo="otro@example.com"), actor=entorno.actor)
        else:
            servicio.registrar(db, TrabajadorCreate(**TRABAJADOR), actor=entorno.actor)
    assert exc.value.code == "CORREO_DUPLICADO"
    assert exc.value.status_code == 409
    entorno.cancelar.assert_not_called()
    servicio.notificacion_correo_service.cancelar_por_cambio_correo.assert_not_called()
    entorno.auditar.assert_not_called()
    db.commit.assert_not_called()
    db.rollback.assert_called_once()


@pytest.mark.parametrize("edicion", [False, True])
def test_correo_duplicado_concurrente(db, entorno, edicion):
    error = IntegrityError("INSERT", {}, MySQLIntegrityError(1062, "Duplicate entry 'x' for key 'trabajador.uq_trabajador_correo'"))
    (entorno.actualizar if edicion else entorno.registrar).side_effect = error
    with pytest.raises(AppError) as exc:
        if edicion:
            servicio.actualizar(db, 1, TrabajadorUpdate(correo="otro@example.com"), actor=entorno.actor)
        else:
            servicio.registrar(db, TrabajadorCreate(**TRABAJADOR), actor=entorno.actor)
    assert exc.value.code == "CORREO_DUPLICADO"
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


@pytest.mark.parametrize("campo", ["nombres", "apellidos"])
@pytest.mark.parametrize("valor", ["José123", "Ana@", "   "])
def test_nombre_invalido_en_entrada(campo, valor):
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        TrabajadorCreate(**{**TRABAJADOR, campo: valor})
    with pytest.raises(ValidationError):
        TrabajadorUpdate(**{campo: valor})
