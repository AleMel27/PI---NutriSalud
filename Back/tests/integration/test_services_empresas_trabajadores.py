from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auditoria import Auditoria
from app.models.empresa import Empresa
from app.models.enums import RolNombre
from app.models.trabajador import Trabajador
from app.models.usuario import Usuario
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import auditoria_repository
from app.schemas.empresa import EmpresaUpdate
from app.schemas.filtros import EmpresaFiltros, TrabajadorFiltros
from app.schemas.paginacion import PaginacionParams
from app.schemas.trabajador import TrabajadorUpdate
from app.services import empresa_service as empresas, trabajador_service as trabajadores
from tests.integration.et_datos import actores_et, entrada_empresa, entrada_trabajador, roles_rbac


def test_empresa_persistencia_parciales_noop_y_conservacion(db, datos, actores_et, motor_pruebas):
    actor = db.get(Usuario, actores_et[RolNombre.ADMINISTRADOR])
    creada = empresas.registrar(db, entrada_empresa(), actor=actor)
    assert empresas.buscar_por_id(db, creada.id_empresa).ruc == creada.ruc
    assert empresas.buscar_por_ruc(db, creada.ruc).id_empresa == creada.id_empresa
    cambiada = empresas.actualizar(db, creada.id_empresa, EmpresaUpdate(telefono=None, razon_social="Modificada"), actor=actor)
    assert cambiada.telefono is None and cambiada.ruc == creada.ruc
    assert empresas.actualizar(db, creada.id_empresa, EmpresaUpdate(razon_social="Modificada"), actor=actor) == cambiada
    propia = trabajadores.registrar(db, entrada_trabajador(creada.id_empresa), actor=actor)
    empresas.desactivar(db, creada.id_empresa, actor=actor)
    assert db.get(Trabajador, propia.id_trabajador).activo
    trabajadores.desactivar(db, propia.id_trabajador, actor=actor)
    empresas.activar(db, creada.id_empresa, actor=actor)
    assert not db.get(Trabajador, propia.id_trabajador).activo
    with Session(motor_pruebas) as lector:
        eventos = lector.scalars(select(Auditoria).where(Auditoria.entidad == "empresa", Auditoria.id_entidad == creada.id_empresa).order_by(Auditoria.id_auditoria)).all()
        assert sorted(e.accion for e in eventos) == ["ACTIVAR", "ACTUALIZAR", "DESACTIVAR", "REGISTRAR"]
        assert eventos[1].detalle == {"campos": ["razon_social", "telefono"]}
        assert lector.get(Empresa, creada.id_empresa) is not None


@pytest.mark.parametrize("rol", list(RolNombre))
def test_matriz_escritura_real(db, datos, actores_et, rol):
    db.commit()
    actor = db.get(Usuario, actores_et[rol])
    if rol == RolNombre.ADMINISTRADOR:
        assert empresas.registrar(db, entrada_empresa(), actor=actor).activo
    else:
        with pytest.raises(AppError) as error:
            empresas.registrar(db, entrada_empresa(), actor=actor)
        assert (error.value.status_code, error.value.code) == (403, "ACCESO_DENEGADO")
    if rol == RolNombre.MEDICO_OCUPACIONAL:
        with pytest.raises(AppError) as error:
            trabajadores.registrar(db, entrada_trabajador(datos.empresa.id_empresa), actor=actor)
        assert error.value.code == "ACCESO_DENEGADO"
    else:
        salida = trabajadores.registrar(db, entrada_trabajador(datos.empresa.id_empresa), actor=actor)
        assert not salida.correo_verificado
        assert trabajadores.actualizar(db, salida.id_trabajador, TrabajadorUpdate(cargo="Nuevo"), actor=actor).cargo == "Nuevo"
        if rol == RolNombre.EVALUADOR:
            for operacion in [trabajadores.desactivar, trabajadores.activar]:
                with pytest.raises(AppError) as error:
                    operacion(db, salida.id_trabajador, actor=actor)
                assert error.value.code == "ACCESO_DENEGADO"
            with pytest.raises(AppError) as error:
                trabajadores.actualizar(db, salida.id_trabajador, TrabajadorUpdate(activo=False), actor=actor)
            assert error.value.code == "ACCESO_DENEGADO"
            assert db.get(Trabajador, salida.id_trabajador).activo
    assert not db.in_transaction() or not db.dirty


def test_documento_compuesto_correo_compartido_y_parcial(db, datos, actores_et):
    actor = db.get(Usuario, actores_et[RolNombre.EVALUADOR])
    empresa_id = datos.empresa.id_empresa
    uno = trabajadores.registrar(db, entrada_trabajador(empresa_id, tipo_documento="DNI", numero_documento="99887766"), actor=actor)
    dos = trabajadores.registrar(db, entrada_trabajador(empresa_id, tipo_documento="CE", numero_documento="99887766"), actor=actor)
    assert uno.correo == dos.correo and uno.id_trabajador != dos.id_trabajador
    assert trabajadores.buscar_por_documento(db, "CE", "99887766").id_trabajador == dos.id_trabajador
    assert trabajadores.buscar_por_id(db, uno.id_trabajador).numero_documento == "99887766"
    with pytest.raises(AppError) as error:
        trabajadores.actualizar(db, dos.id_trabajador, TrabajadorUpdate(tipo_documento="DNI"), actor=actor)
    assert error.value.code == "DOCUMENTO_DUPLICADO"
    cambiada = trabajadores.actualizar(db, dos.id_trabajador, TrabajadorUpdate(numero_documento="ABC", telefono=None), actor=actor)
    assert cambiada.numero_documento == "ABC" and cambiada.tipo_documento == "CE"
    with pytest.raises(AppError) as error:
        trabajadores.actualizar(db, dos.id_trabajador, TrabajadorUpdate(tipo_documento="DNI"), actor=actor)
    assert (error.value.status_code, error.value.code) == (422, "ERROR_VALIDACION")
    assert db.get(Trabajador, dos.id_trabajador).tipo_documento == "CE"


def test_correo_cancela_pendientes_y_conserva_historia_y_relacion(db, datos, actores_et, motor_pruebas):
    actor = db.get(Usuario, actores_et[RolNombre.EVALUADOR])
    trabajador = datos.trabajador
    empresa = trabajador.empresa
    trabajador.correo_verificado, trabajador.fecha_verificacion_correo = True, datos.fecha
    solicitudes = []
    for i in range(12):
        solicitudes.append(VerificacionCorreo(id_trabajador=trabajador.id_trabajador, correo_destino=trabajador.correo,
            codigo_hash="a" * 64, estado="PENDIENTE", intentos=i % 3, fecha_creacion=datos.fecha,
            fecha_expiracion=datos.fecha + timedelta(minutes=10)))
    for estado in ["VERIFICADO", "EXPIRADO", "BLOQUEADO", "CANCELADO"]:
        solicitudes.append(VerificacionCorreo(id_trabajador=trabajador.id_trabajador, correo_destino=trabajador.correo,
            codigo_hash="b" * 64, estado=estado, intentos=3, fecha_creacion=datos.fecha,
            fecha_expiracion=datos.fecha + timedelta(minutes=10),
            fecha_verificacion=datos.fecha if estado == "VERIFICADO" else None))
    otra = VerificacionCorreo(id_trabajador=trabajador.id_trabajador, correo_destino="otro@example.com", codigo_hash="c" * 64,
        estado="PENDIENTE", fecha_creacion=datos.fecha, fecha_expiracion=datos.fecha + timedelta(minutes=10))
    db.add_all([*solicitudes, otra])
    db.flush()
    trabajador_id, otra_id = trabajador.id_trabajador, otra.id_verificacion
    ids = [s.id_verificacion for s in solicitudes]
    db.commit()
    # Misma dirección según EmailStr: el dominio se normaliza sin reiniciar verificación.
    mismo = trabajadores.actualizar(db, trabajador_id, TrabajadorUpdate(correo=trabajador.correo.replace("example.com", "EXAMPLE.COM")), actor=actor)
    assert mismo.correo_verificado
    cargadas = [db.get(VerificacionCorreo, identifier) for identifier in ids]
    resultado = trabajadores.actualizar(db, trabajador_id, TrabajadorUpdate(correo="nuevo@example.com"), actor=actor)
    assert not resultado.correo_verificado and resultado.fecha_verificacion_correo is None
    assert trabajador.empresa.id_empresa == trabajador.id_empresa == empresa.id_empresa
    with Session(motor_pruebas) as lector:
        estados = [lector.get(VerificacionCorreo, identifier).estado for identifier in ids]
        assert estados == ["CANCELADO"] * 12 + ["VERIFICADO", "EXPIRADO", "BLOQUEADO", "CANCELADO"]
        assert lector.get(VerificacionCorreo, otra_id).estado == "PENDIENTE"
        assert lector.get(VerificacionCorreo, ids[12]).fecha_verificacion == datos.fecha
        assert [lector.get(VerificacionCorreo, identifier).intentos for identifier in ids[:12]] == [i % 3 for i in range(12)]
        evento = lector.scalar(select(Auditoria).where(Auditoria.entidad == "trabajador", Auditoria.id_entidad == trabajador_id))
        assert evento.detalle == {"campos": ["correo"]}
        assert "nuevo@example.com" not in str(evento.detalle)
    assert all(s.estado == "CANCELADO" for s in cargadas[:12])


@pytest.mark.parametrize("entidad", ["empresa", "trabajador"])
def test_error_auditoria_revierte_alta(db, datos, actores_et, monkeypatch, motor_pruebas, entidad):
    actor = db.get(Usuario, actores_et[RolNombre.ADMINISTRADOR])
    db.commit()
    original = auditoria_repository.registrar
    ids = []
    def fallar(session, evento):
        ids.append(evento.id_entidad)
        evento.accion = None
        return original(session, evento)
    monkeypatch.setattr(auditoria_repository, "registrar", fallar)
    with pytest.raises(IntegrityError) as error:
        if entidad == "empresa":
            empresas.registrar(db, entrada_empresa(), actor=actor)
        else:
            trabajadores.registrar(db, entrada_trabajador(datos.empresa.id_empresa), actor=actor)
    assert error.value.orig.args[0] == 1048
    with Session(motor_pruebas) as lector:
        assert lector.get(Empresa if entidad == "empresa" else Trabajador, ids[0]) is None
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.entidad == entidad, Auditoria.id_entidad == ids[0])) == 0


def test_error_auditoria_revierte_correo_y_cancelacion(db, datos, actores_et, monkeypatch, motor_pruebas):
    actor = db.get(Usuario, actores_et[RolNombre.EVALUADOR])
    trabajador_id = datos.trabajador.id_trabajador
    anterior = datos.trabajador.correo
    datos.trabajador.correo_verificado = True
    datos.trabajador.fecha_verificacion_correo = datos.fecha
    solicitud = VerificacionCorreo(id_trabajador=trabajador_id, correo_destino=anterior, codigo_hash="a" * 64,
        fecha_creacion=datos.fecha, fecha_expiracion=datos.fecha + timedelta(minutes=10), estado="PENDIENTE")
    db.add(solicitud)
    db.flush()
    solicitud_id = solicitud.id_verificacion
    db.commit()
    original = auditoria_repository.registrar
    def fallar(session, evento):
        evento.accion = None
        return original(session, evento)
    monkeypatch.setattr(auditoria_repository, "registrar", fallar)
    with pytest.raises(IntegrityError):
        trabajadores.actualizar(db, trabajador_id, TrabajadorUpdate(correo="fallido@example.com"), actor=actor)
    with Session(motor_pruebas) as lector:
        trabajador = lector.get(Trabajador, trabajador_id)
        assert trabajador.correo == anterior and trabajador.correo_verificado
        assert trabajador.fecha_verificacion_correo == datos.fecha
        assert lector.get(VerificacionCorreo, solicitud_id).estado == "PENDIENTE"
        assert lector.scalar(select(func.count()).select_from(Auditoria).where(Auditoria.entidad == "trabajador", Auditoria.id_entidad == trabajador_id)) == 0


def test_transferencia_pendiente_y_activacion_con_empresa_inactiva(db, datos, actores_et):
    actor = db.get(Usuario, actores_et[RolNombre.ADMINISTRADOR])
    identifier = datos.trabajador.id_trabajador
    anterior = datos.empresa.id_empresa
    destino = empresas.registrar(db, entrada_empresa(), actor=actor)
    with pytest.raises(AppError) as error:
        trabajadores.actualizar(db, identifier, TrabajadorUpdate(id_empresa=destino.id_empresa), actor=actor)
    assert error.value.code == "ACCESO_DENEGADO"
    assert db.get(Trabajador, identifier).id_empresa == anterior
    trabajadores.desactivar(db, identifier, actor=actor)
    empresas.actualizar(db, anterior, EmpresaUpdate(activo=False), actor=actor)
    for datos_update in [None, TrabajadorUpdate(activo=True)]:
        with pytest.raises(AppError) as error:
            if datos_update is None:
                trabajadores.activar(db, identifier, actor=actor)
            else:
                trabajadores.actualizar(db, identifier, datos_update, actor=actor)
        assert error.value.code == "EMPRESA_INACTIVA"
    assert not db.get(Trabajador, identifier).activo
    with pytest.raises(AppError) as error:
        trabajadores.registrar(db, entrada_trabajador(anterior), actor=actor)
    assert error.value.code == "EMPRESA_INACTIVA"


@pytest.mark.parametrize("cambio", ["rol", "inactivo"])
def test_actor_precargado_no_omite_revocacion(db, datos, actores_et, motor_pruebas, cambio):
    identificador = actores_et[RolNombre.ADMINISTRADOR]
    actor = db.get(Usuario, identificador)
    assert actor.rol.nombre == RolNombre.ADMINISTRADOR
    with Session(motor_pruebas) as otra:
        actual = otra.get(Usuario, identificador)
        if cambio == "rol":
            actual.id_rol = otra.get(Usuario, actores_et[RolNombre.MEDICO_OCUPACIONAL]).id_rol
        else:
            actual.activo = False
        otra.commit()
    with pytest.raises(AppError) as error:
        empresas.registrar(db, entrada_empresa(), actor=actor)
    assert error.value.code == "ACCESO_DENEGADO"


@pytest.mark.parametrize("cantidad", [1, 10, 50])
@pytest.mark.parametrize("entidad", ["empresa", "trabajador"])
def test_listados_dos_select_y_dto_sin_n_mas_uno(db, datos, motor_pruebas, consultas, cantidad, entidad):
    empresa_id, marca = datos.empresa.id_empresa, datos.marca
    if entidad == "empresa":
        for i in range(cantidad - 1):
            db.add(Empresa(**entrada_empresa(razon_social=f"Prueba {marca} {i}").model_dump()))
        filtros = EmpresaFiltros(busqueda=marca)
        servicio = empresas
    else:
        for i in range(cantidad - 1):
            db.add(Trabajador(**entrada_trabajador(empresa_id, apellidos=f"Lista {i}").model_dump(), correo_verificado=False))
        filtros = TrabajadorFiltros(id_empresa=empresa_id, activo=True, correo_verificado=False)
        servicio = trabajadores
    db.commit()
    consultas.clear()
    with Session(motor_pruebas, autoflush=False, expire_on_commit=True) as nueva:
        salida = servicio.listar(nueva, filtros, PaginacionParams(size=cantidad))
        assert len(salida.items) == salida.total == cantidad
        assert len(consultas) == 2
    salida.model_dump_json()
    assert len(consultas) == 2


def test_filtros_false_autoescape_y_pagina_vacia(db, datos, actores_et):
    actor = db.get(Usuario, actores_et[RolNombre.ADMINISTRADOR])
    creada = empresas.registrar(db, entrada_empresa(razon_social=f"{datos.marca}50%_/", activo=False), actor=actor)
    assert empresas.listar(db, EmpresaFiltros(busqueda=f"{datos.marca}50%_/", activo=False), PaginacionParams()).total == 1
    assert empresas.listar(db, EmpresaFiltros(busqueda=f"{datos.marca}50%_/", activo=True), PaginacionParams()).total == 0
    pagina = empresas.listar(db, EmpresaFiltros(busqueda=creada.ruc), PaginacionParams(page=9))
    assert pagina.items == [] and pagina.page == 9 and pagina.total == pagina.total_pages == 1
    identifier = datos.trabajador.id_trabajador
    trabajadores.actualizar(db, identifier, TrabajadorUpdate(apellidos=f"{datos.marca}50%_/", activo=False), actor=actor)
    filtro = TrabajadorFiltros(busqueda=f"{datos.marca}50%_/", activo=False, correo_verificado=False)
    assert trabajadores.listar(db, filtro, PaginacionParams()).total == 1
    assert trabajadores.listar(db, TrabajadorFiltros(busqueda=f"{datos.marca}50%_/", activo=True), PaginacionParams()).total == 0


def test_cancelacion_orm_sincroniza_instancias_antes_de_commit(db, datos):
    from app.repositories import verificacion_correo_repository

    registros = []
    for estado in ["PENDIENTE", "VERIFICADO"]:
        registros.append(VerificacionCorreo(id_trabajador=datos.trabajador.id_trabajador,
            correo_destino=datos.trabajador.correo, codigo_hash="a" * 64, estado=estado,
            fecha_creacion=datos.fecha, fecha_expiracion=datos.fecha + timedelta(minutes=10),
            fecha_verificacion=datos.fecha if estado == "VERIFICADO" else None))
    db.add_all(registros)
    db.flush()
    assert verificacion_correo_repository.cancelar_pendientes(db, datos.trabajador.id_trabajador, datos.trabajador.correo) == 1
    assert registros[0].estado == "CANCELADO" and registros[1].estado == "VERIFICADO"
    assert db.in_transaction()


@pytest.mark.parametrize("entidad", ["empresa", "trabajador"])
def test_select_de_autorizacion_separados_del_listado(db, datos, actores_et, consultas, entidad):
    actor = db.get(Usuario, actores_et[RolNombre.ADMINISTRADOR])
    consultas.clear()
    autorizado = empresas.autorizar_actor(db, actor, RolNombre.ADMINISTRADOR)
    assert autorizado is actor and len(consultas) == 1
    assert all("password_hash" not in consulta for consulta in consultas)
    consultas.clear()
    if entidad == "empresa":
        empresas.listar(db, EmpresaFiltros(), PaginacionParams())
    else:
        trabajadores.listar(db, TrabajadorFiltros(), PaginacionParams())
    assert len(consultas) == 2
    db.rollback()
