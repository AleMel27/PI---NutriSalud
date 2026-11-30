from datetime import datetime
from unittest.mock import call

from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.enums import EstadoVerificacionCorreo
from app.models.verificacion_correo import VerificacionCorreo
from app.repositories import verificacion_correo_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = VerificacionCorreo(id_verificacion=7) if encontrado else None
    db.scalar.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    consulta = db.scalar.call_args.args[0]
    assert consulta.whereclause.compare(VerificacionCorreo.id_verificacion == 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = VerificacionCorreo()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, VerificacionCorreo())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("bloquear", [False, True])
def test_bloqueo_opcional_refresca_identidad_existente(db, bloquear):
    db.scalar.return_value = None
    assert repo.buscar_por_id(db, 7, bloquear=bloquear) is None
    consulta = db.scalar.call_args.args[0]
    assert consulta.whereclause.compare(VerificacionCorreo.id_verificacion == 7)
    if bloquear:
        assert consulta._for_update_arg is not None
        assert consulta.get_execution_options()["populate_existing"] is True
    else:
        assert consulta._for_update_arg is None
        assert "populate_existing" not in consulta.get_execution_options()


@pytest.mark.parametrize("correo", [None, "trabajador@example.com"])
@pytest.mark.parametrize("encontrado", [True, False])
def test_ultima_solicitud_y_correo(db, correo, encontrado):
    entidad = VerificacionCorreo(id_verificacion=1) if encontrado else None
    db.scalar.return_value = entidad
    assert repo.obtener_ultima(db, 7, correo_destino=correo) is entidad
    consulta = db.scalar.call_args.args[0]
    condiciones = [VerificacionCorreo.id_trabajador == 7]
    if correo is not None:
        condiciones.append(VerificacionCorreo.correo_destino == correo)
    assert consulta.whereclause.compare(and_(*condiciones))
    assert [str(c) for c in consulta._order_by_clauses] == [
        "verificacion_correo.fecha_creacion DESC", "verificacion_correo.id_verificacion DESC"]
    assert consulta._limit_clause.value == 1


@pytest.mark.parametrize("correo,vacio", [(None, True), ("trabajador@example.com", False)])
def test_pendientes_paginadas_sin_decidir_expiracion(db, correo, vacio):
    entidades = [] if vacio else [VerificacionCorreo(fecha_expiracion=datetime(2020, 1, 1))]
    db.scalars.return_value.all.return_value = entidades
    assert repo.listar_pendientes(db, 7, correo_destino=correo, offset=10, limit=5) is entidades
    consulta = db.scalars.call_args.args[0]
    condiciones = [VerificacionCorreo.id_trabajador == 7]
    if correo is not None:
        condiciones.append(VerificacionCorreo.correo_destino == correo)
    condiciones.append(VerificacionCorreo.estado == EstadoVerificacionCorreo.PENDIENTE)
    assert consulta.whereclause.compare(and_(*condiciones))
    assert [str(c) for c in consulta._order_by_clauses] == [
        "verificacion_correo.fecha_creacion DESC", "verificacion_correo.id_verificacion DESC"]
    assert consulta._offset_clause.value == 10 and consulta._limit_clause.value == 5


@pytest.mark.parametrize("correo,cantidad", [(None, 0), ("trabajador@example.com", 4)])
def test_conteo_periodo_aportado_por_service(db, correo, cantidad):
    desde, hasta = datetime(2026, 1, 1, 10), datetime(2026, 1, 1, 11)
    db.scalar.return_value = cantidad
    assert repo.contar_en_periodo(db, 7, desde, hasta, correo_destino=correo) == cantidad
    consulta = db.scalar.call_args.args[0]
    condiciones = [VerificacionCorreo.id_trabajador == 7]
    if correo is not None:
        condiciones.append(VerificacionCorreo.correo_destino == correo)
    condiciones.extend([VerificacionCorreo.fecha_creacion >= desde, VerificacionCorreo.fecha_creacion < hasta])
    assert consulta.whereclause.compare(and_(*condiciones))
    assert consulta._limit_clause is None and consulta._offset_clause is None
    assert str(consulta.selected_columns[0]) == "count(*)"


def test_actualizar_estado_intentos_y_fecha_sin_tocar_hash(db):
    entidad = VerificacionCorreo(codigo_hash="a" * 64, correo_destino="trabajador@example.com")
    fecha = datetime(2026, 1, 1, 10)
    assert repo.actualizar(db, entidad, estado=EstadoVerificacionCorreo.VERIFICADO,
                           intentos=2, fecha_verificacion=fecha) is entidad
    assert entidad.estado == "VERIFICADO" and entidad.intentos == 2 and entidad.fecha_verificacion == fecha
    assert entidad.codigo_hash == "a" * 64 and entidad.correo_destino == "trabajador@example.com"
    assert db.mock_calls == [call.flush()]


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, VerificacionCorreo(), estado=EstadoVerificacionCorreo.BLOQUEADO,
                        intentos=5, fecha_verificacion=None)
