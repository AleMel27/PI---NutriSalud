from datetime import datetime
from unittest.mock import call

from sqlalchemy import and_
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.enums import TipoDocumento
from app.models.trabajador import Trabajador
from app.repositories import trabajador_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = Trabajador(id_trabajador=7) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    db.get.assert_called_once_with(Trabajador, 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = Trabajador()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, Trabajador())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("tipo", ["DNI", "CE", "PASAPORTE"])
@pytest.mark.parametrize("encontrado", [True, False])
def test_documento_compuesto(db, tipo, encontrado):
    tipo = TipoDocumento(tipo)
    entidad = Trabajador(id_trabajador=1) if encontrado else None
    db.scalar.return_value = entidad
    assert repo.buscar_por_documento(db, tipo, "01234567") is entidad
    assert db.scalar.call_args.args[0].whereclause.compare(and_(
        Trabajador.tipo_documento == tipo, Trabajador.numero_documento == "01234567"))


@pytest.mark.parametrize("filtros", [
    {}, {"busqueda": "Peña%_", "id_empresa": 2, "activo": False, "correo_verificado": False},
    {"activo": True, "correo_verificado": True},
])
def test_listado_y_conteo_filtrados(db, filtros):
    condiciones = []
    if "busqueda" in filtros:
        busqueda = filtros["busqueda"]
        condiciones.append(or_(Trabajador.nombres.contains(busqueda, autoescape=True),
                               Trabajador.apellidos.contains(busqueda, autoescape=True),
                               Trabajador.numero_documento.contains(busqueda, autoescape=True)))
    if "id_empresa" in filtros:
        condiciones.append(Trabajador.id_empresa == filtros["id_empresa"])
    if "activo" in filtros:
        condiciones.append(Trabajador.activo == filtros["activo"])
    if "correo_verificado" in filtros:
        condiciones.append(Trabajador.correo_verificado == filtros["correo_verificado"])
    db.scalars.return_value.all.return_value = []
    db.scalar.return_value = 0
    assert repo.listar(db, offset=10, limit=5, **filtros) == []
    listado = db.scalars.call_args.args[0]
    if condiciones:
        assert listado.whereclause.compare(and_(*condiciones))
    else:
        assert listado.whereclause is None
    assert [str(c) for c in listado._order_by_clauses] == [
        "trabajador.apellidos", "trabajador.nombres", "trabajador.id_trabajador"]
    assert listado._offset_clause.value == 10 and listado._limit_clause.value == 5
    assert repo.contar(db, **filtros) == 0
    conteo = db.scalar.call_args.args[0]
    if condiciones:
        assert conteo.whereclause.compare(listado.whereclause)
    else:
        assert conteo.whereclause is None
    assert conteo._limit_clause is None and conteo._offset_clause is None
    assert str(conteo.selected_columns[0]) == "count(*)"


def test_lista_con_resultados_y_conteo(db):
    entidades = [Trabajador(id_trabajador=1)]
    db.scalars.return_value.all.return_value = entidades
    db.scalar.return_value = 8
    assert repo.listar(db) is entidades
    assert repo.contar(db) == 8


def test_persistir_trabajador_sin_invalidaciones_automaticas(db):
    fecha = datetime(2026, 1, 1)
    trabajador = Trabajador(correo_verificado=1, fecha_verificacion_correo=fecha)
    trabajador.correo = "nuevo@example.com"
    trabajador.telefono = None
    assert repo.actualizar(db, trabajador) is trabajador
    assert trabajador.correo_verificado == 1 and trabajador.fecha_verificacion_correo == fecha
    assert db.mock_calls == [call.flush()]


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, Trabajador())
