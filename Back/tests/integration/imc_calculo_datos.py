from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event
from sqlalchemy.orm import with_loader_criteria

from app.models.clasificacion_imc import ClasificacionIMC
from tests.calculos_datos import CATALOGO_IMC
from tests.integration.conftest import id_catalogo_libre


@pytest.fixture
def catalogo_imc_aislado(db):
    marca = uuid4().hex[:8]
    filas = []
    for nombre, minimo, maximo, orden in CATALOGO_IMC:
        fila = ClasificacionIMC(id_clasificacion=id_catalogo_libre(db, ClasificacionIMC),
            nombre=f'{nombre} {marca}', imc_minimo=Decimal(minimo), imc_maximo=Decimal(maximo), orden=orden)
        db.add(fila)
        filas.append(fila)
    db.flush()
    propias = [f.id_clasificacion for f in filas]
    # Reservar antes del filtro, considerando también las filas ajenas del catálogo.
    id_solapada = id_catalogo_libre(db, ClasificacionIMC)

    def aislar(operacion):
        if operacion.is_select:
            operacion.statement = operacion.statement.options(with_loader_criteria(
                ClasificacionIMC, ClasificacionIMC.id_clasificacion.in_(propias),
            ))

    event.listen(db, 'do_orm_execute', aislar)
    try:
        yield SimpleNamespace(db=db, filas=filas, ids=propias, id_solapada=id_solapada, marca=marca)
    finally:
        event.remove(db, 'do_orm_execute', aislar)
        db.rollback()
