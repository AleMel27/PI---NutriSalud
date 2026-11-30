from unittest.mock import call

from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
import pytest

from app.models.empresa import Empresa
from app.repositories import empresa_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = Empresa(id_empresa=7) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 7) is entidad
    db.get.assert_called_once_with(Empresa, 7)
    db.flush.assert_not_called()


def test_registrar_agrega_y_hace_flush(db):
    entidad = Empresa()
    assert repo.registrar(db, entidad) is entidad
    assert db.mock_calls == [call.add(entidad), call.flush()]


@pytest.mark.parametrize("paso", ["add", "flush"])
def test_registrar_propaga_errores_de_integridad(db, paso):
    error = IntegrityError("operación ficticia", {}, Exception("restricción ficticia"))
    getattr(db, paso).side_effect = error
    with pytest.raises(IntegrityError) as capturada:
        repo.registrar(db, Empresa())
    assert capturada.value is error
    if paso == "add":
        db.flush.assert_not_called()


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_ruc(db, encontrado):
    entidad = Empresa(ruc="20123456789") if encontrado else None
    db.scalar.return_value = entidad
    assert repo.buscar_por_ruc(db, "20123456789") is entidad
    assert db.scalar.call_args.args[0].whereclause.compare(Empresa.ruc == "20123456789")


@pytest.mark.parametrize("activo", [None, False, True])
@pytest.mark.parametrize("busqueda", [None, "Compañía", "20%_/' OR 1=1"])
def test_filtros_paginacion_y_conteo(db, activo, busqueda):
    db.scalars.return_value.all.return_value = []
    db.scalar.return_value = 0
    assert repo.listar(db, activo=activo, busqueda=busqueda, offset=15, limit=5) == []
    listado = db.scalars.call_args.args[0]
    condiciones = []
    if busqueda is not None:
        condiciones.append(or_(Empresa.razon_social.contains(busqueda, autoescape=True),
                               Empresa.ruc.contains(busqueda, autoescape=True)))
        assert busqueda not in str(listado.compile())
    if activo is not None:
        condiciones.append(Empresa.activo == activo)
    if condiciones:
        assert listado.whereclause.compare(and_(*condiciones))
    else:
        assert listado.whereclause is None
    assert listado._offset_clause.value == 15 and listado._limit_clause.value == 5
    assert [str(c) for c in listado._order_by_clauses] == ["empresa.id_empresa"]
    assert repo.contar(db, activo=activo, busqueda=busqueda) == 0
    conteo = db.scalar.call_args.args[0]
    if condiciones:
        assert conteo.whereclause.compare(listado.whereclause)
    else:
        assert conteo.whereclause is None
    assert conteo._limit_clause is None and conteo._offset_clause is None
    assert str(conteo.selected_columns[0]) == "count(*)"


def test_listado_no_vacio_y_conteo(db):
    entidades = [Empresa(id_empresa=1)]
    db.scalars.return_value.all.return_value = entidades
    db.scalar.return_value = 2
    assert repo.listar(db) is entidades
    assert repo.contar(db) == 2


def test_persistir_empresa_modificada(db):
    empresa = Empresa(id_empresa=1, nombre_contacto="Contacto anterior", activo=1)
    empresa.razon_social = "Empresa ficticia"
    empresa.nombre_contacto = None
    empresa.activo = 0
    assert repo.actualizar(db, empresa) is empresa
    assert empresa.nombre_contacto is None and empresa.activo == 0
    assert db.mock_calls == [call.flush()]


def test_actualizacion_propaga_error(db):
    db.flush.side_effect = IntegrityError("ficticio", {}, Exception("ficticio"))
    with pytest.raises(IntegrityError):
        repo.actualizar(db, Empresa())
