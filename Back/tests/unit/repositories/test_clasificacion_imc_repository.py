from sqlalchemy.exc import SQLAlchemyError
import pytest

from app.models.clasificacion_imc import ClasificacionIMC
from app.repositories import clasificacion_imc_repository as repo


@pytest.mark.parametrize("encontrado", [True, False])
def test_buscar_por_id(db, encontrado):
    entidad = ClasificacionIMC(id_clasificacion=1) if encontrado else None
    db.get.return_value = entidad
    assert repo.buscar_por_id(db, 1) is entidad
    db.get.assert_called_once_with(ClasificacionIMC, 1)
    db.flush.assert_not_called()


@pytest.mark.parametrize("vacio", [True, False])
def test_listar_ordenado(db, vacio):
    entidades = [] if vacio else [ClasificacionIMC(id_clasificacion=1)]
    db.scalars.return_value.all.return_value = entidades
    assert repo.listar(db) is entidades
    consulta = db.scalars.call_args.args[0]
    assert [str(c) for c in consulta._order_by_clauses] == ['clasificacion_imc.orden', 'clasificacion_imc.id_clasificacion']
    assert consulta.whereclause is None
    db.add.assert_not_called()
    db.flush.assert_not_called()


def test_propaga_error_de_lectura(db):
    error = SQLAlchemyError("fallo ficticio")
    db.get.side_effect = error
    with pytest.raises(SQLAlchemyError) as capturada:
        repo.buscar_por_id(db, 1)
    assert capturada.value is error
