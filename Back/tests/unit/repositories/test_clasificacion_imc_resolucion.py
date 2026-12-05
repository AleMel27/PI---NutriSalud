from decimal import Decimal

import pytest
from sqlalchemy import and_
from sqlalchemy.exc import MultipleResultsFound, OperationalError

from app.models.clasificacion_imc import ClasificacionIMC
from app.repositories import clasificacion_imc_repository as repo


@pytest.mark.parametrize('encontrada', [False, True])
def test_resuelve_unica_o_ausente_con_una_consulta_acotada(db, encontrada):
    entidad = ClasificacionIMC(id_clasificacion=7) if encontrada else None
    db.scalars.return_value.one_or_none.return_value = entidad
    imc = Decimal('25.00')
    assert repo.buscar_por_imc(db, imc) is entidad
    consulta = db.scalars.call_args.args[0]
    assert consulta.whereclause.compare(and_(ClasificacionIMC.imc_minimo <= imc, ClasificacionIMC.imc_maximo > imc))
    assert consulta._limit_clause.value == 2
    db.scalars.assert_called_once()
    db.scalars.return_value.one_or_none.assert_called_once_with()
    db.flush.assert_not_called()


def test_solapamiento_no_se_convierte_en_primera_coincidencia(db):
    db.scalars.return_value.one_or_none.side_effect = MultipleResultsFound('Más de una clasificación')
    with pytest.raises(MultipleResultsFound):
        repo.buscar_por_imc(db, Decimal('25.00'))
    db.commit.assert_not_called()
    db.rollback.assert_not_called()


def test_error_de_base_se_propaga_sin_transaccion_propia(db):
    fallo = OperationalError('ficticio', {}, Exception('ficticio'))
    db.scalars.side_effect = fallo
    with pytest.raises(OperationalError) as error:
        repo.buscar_por_imc(db, Decimal('25.00'))
    assert error.value is fallo


def test_catalogo_propuesto_contiguo_y_compatible_con_modelo_y_schema():
    from app.schemas.clasificacion_imc import ClasificacionIMCCreateInterno
    from tests.calculos_datos import CATALOGO_IMC

    filas = [ClasificacionIMCCreateInterno(nombre=n, imc_minimo=a, imc_maximo=b, orden=o)
             for n, a, b, o in CATALOGO_IMC]
    assert len({f.nombre for f in filas}) == 6
    assert [f.orden for f in filas] == list(range(1, 7))
    assert all(a.imc_maximo == b.imc_minimo for a, b in zip(filas, filas[1:]))
    assert filas[0].imc_minimo <= Decimal('3.20') and filas[-1].imc_maximo > Decimal('300.00')
    assert filas[-1].imc_maximo == Decimal('999.99')
    assert all(len(f.nombre) <= ClasificacionIMC.__table__.c.nombre.type.length for f in filas)
    columna = ClasificacionIMC.__table__.c.imc_maximo.type
    assert (columna.precision, columna.scale) == (5, 2)
