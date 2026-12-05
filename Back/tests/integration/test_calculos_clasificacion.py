from decimal import Decimal

import pytest
from sqlalchemy import cast, literal, select
from sqlalchemy.exc import MultipleResultsFound
from sqlalchemy.orm import Session

from app.models.clasificacion_imc import ClasificacionIMC
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.repositories import clasificacion_imc_repository as repo
from app.schemas.evaluacion_imc import EvaluacionIMCResponse
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalResponse
from app.utils.calculos import calcular_imc, calcular_altura_salto, calcular_potencia
from tests.integration.imc_calculo_datos import catalogo_imc_aislado
from tests.unit.datos import EVALUACION_RESPUESTA


@pytest.mark.parametrize('imc,categoria', [
    ('0.00', 0), ('3.20', 0), ('16.33', 0), ('18.49', 0), ('18.50', 1),
    ('24.49', 1), ('24.99', 1), ('25.00', 2), ('27.76', 2), ('29.99', 2),
    ('30.00', 3), ('32.65', 3), ('34.99', 3), ('35.00', 4), ('37.55', 4),
    ('39.99', 4), ('40.00', 5), ('42.45', 5), ('300.00', 5), ('999.98', 5),
])
def test_mysql_resuelve_intervalos_semiabiertos(catalogo_imc_aislado, consultas, imc, categoria):
    e = catalogo_imc_aislado
    consultas.clear()
    resultado = repo.buscar_por_imc(e.db, Decimal(imc))
    assert resultado is e.filas[categoria]
    assert len(consultas) == 1 and 'LIMIT' in consultas[0]
    assert e.db.in_transaction()  # El repository no confirma ni cierra.


@pytest.mark.parametrize('imc', ['-0.01', '999.99', '1000.00'])
def test_mysql_ausencia_y_extremo_superior_exclusivo(catalogo_imc_aislado, consultas, imc):
    consultas.clear()
    assert repo.buscar_por_imc(catalogo_imc_aislado.db, Decimal(imc)) is None
    assert len(consultas) == 1


def test_mysql_solapamiento_no_devuelve_primera_coincidencia(catalogo_imc_aislado, consultas):
    e = catalogo_imc_aislado
    e.db.add(ClasificacionIMC(id_clasificacion=e.id_solapada, nombre=f'Solapada {e.marca}',
        imc_minimo=Decimal('20.00'), imc_maximo=Decimal('27.00'), orden=7))
    e.db.flush()
    e.ids.append(e.id_solapada)
    consultas.clear()
    with pytest.raises(MultipleResultsFound):
        repo.buscar_por_imc(e.db, Decimal('24.49'))
    assert len(consultas) == 1 and e.db.in_transaction()
    # Sigue siendo única donde la fila adicional no coincide.
    assert repo.buscar_por_imc(e.db, Decimal('18.50')) is e.filas[1]


@pytest.mark.parametrize('peso,categoria', [('73.98', 1), ('99.98', 2), ('119.98', 3), ('139.98', 4), ('159.98', 5)])
def test_redondeo_cambia_categoria_y_se_clasifica_valor_que_se_mostrara(catalogo_imc_aislado, peso, categoria):
    e = catalogo_imc_aislado
    peso, talla = Decimal(peso), Decimal('2.00')
    raw = peso / talla ** 2
    imc = calcular_imc(peso, talla)
    assert imc - raw == Decimal('0.005')
    assert repo.buscar_por_imc(e.db, raw) is e.filas[categoria - 1]
    assert repo.buscar_por_imc(e.db, imc) is e.filas[categoria]


def test_aislamiento_conserva_clasificaciones_ficticias_ajenas(catalogos, catalogo_imc_aislado, motor_pruebas):
    e = catalogo_imc_aislado
    with Session(motor_pruebas) as ajena:
        filas = [ajena.get(ClasificacionIMC, identifier) for identifier in catalogos.clases]
        assert all(f.imc_minimo <= Decimal('24.49') < f.imc_maximo for f in filas)
        assert all(f.id_clasificacion not in e.ids for f in filas)
    assert repo.buscar_por_imc(e.db, Decimal('24.49')) is e.filas[1]


def test_decimal_real_y_respuestas_sin_registrar_evaluaciones(catalogo_imc_aislado, consultas):
    e = catalogo_imc_aislado
    peso, talla = Decimal('75.05'), Decimal('1.75')
    imc = calcular_imc(peso, talla)
    altura = calcular_altura_salto(Decimal('220.0'), Decimal('260.0'))
    potencia = calcular_potencia(peso, altura)
    # MySQL devuelve los tipos físicos existentes; no se insertan evaluaciones ni detalles.
    recuperados = e.db.execute(select(
        cast(literal(imc), EvaluacionIMC.__table__.c.imc.type),
        cast(literal(altura), EvaluacionSaltoVertical.__table__.c.altura_salto_cm.type),
        cast(literal(potencia), EvaluacionSaltoVertical.__table__.c.potencia_pico_w.type),
    )).one()
    assert recuperados == (imc, altura, potencia)
    assert [v.as_tuple().exponent for v in recuperados] == [-2, -1, -2]
    clase = repo.buscar_por_imc(e.db, recuperados[0])
    respuesta = EvaluacionIMCResponse(id_evaluacion=1, evaluacion=EVALUACION_RESPUESTA,
        peso_kg=peso, talla_m=talla, imc=recuperados[0], id_clasificacion=clase.id_clasificacion,
        clasificacion=clase)
    salto = EvaluacionSaltoVerticalResponse(id_evaluacion=1, id_autorizacion=1,
        evaluacion=dict(EVALUACION_RESPUESTA, id_tipo_evaluacion=2), peso_kg=peso,
        alcance_pie_cm='220.0', alcance_salto_cm='260.0', altura_salto_cm=recuperados[1], potencia_pico_w=recuperados[2])
    total = len(consultas)
    assert '24.51' in respuesta.model_dump_json() and '3772.77' in salto.model_dump_json()
    assert len(consultas) == total
