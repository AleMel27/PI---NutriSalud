from sqlalchemy.exc import SQLAlchemyError
import pytest

from app.models.rol import Rol
from app.repositories import rol_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = Rol(id_rol=1) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 1) is entidad
    db.get.assert_called_once_with(Rol, 1)
    db.flush.assert_not_called()


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_clave(db, encontrado):
    entidad = Rol(nombre='EVALUADOR') if encontrado else None
    db.scalar.return_value = entidad
    assert repo.buscar_por_nombre(db, 'EVALUADOR') is entidad
    consulta = db.scalar.call_args.args[0]
    assert consulta.whereclause.compare(Rol.nombre == 'EVALUADOR')
    db.flush.assert_not_called()


@pytest.mark.parametrize("vacio", [True, False])
def test_listar_ordenado(db, vacio):
    entidades = [] if vacio else [Rol(id_rol=1)]
    db.scalars.return_value.all.return_value = entidades
    assert repo.listar(db) is entidades
    consulta = db.scalars.call_args.args[0]
    assert [str(c) for c in consulta._order_by_clauses] == ['rol.id_rol']
    assert consulta.whereclause is None
    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_propaga_error_de_lectura(db):
    error = SQLAlchemyError("fallo ficticio")
    db.get.side_effect = error
    with pytest.raises(SQLAlchemyError) as capturada:
        repo.buscar_por_id(db, 1)
    assert capturada.value is error
