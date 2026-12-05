from decimal import Decimal, FloatOperation, ROUND_DOWN, getcontext, localcontext

import pytest
from pydantic import TypeAdapter, ValidationError

from app.core.exceptions import AppError
from app.models.evaluacion_imc import EvaluacionIMC
from app.models.evaluacion_salto_vertical import EvaluacionSaltoVertical
from app.schemas._common import AlturaSalto
from app.schemas.evaluacion_imc import EvaluacionIMCBase, EvaluacionIMCCreateInterno, EvaluacionIMCResponse
from app.schemas.evaluacion_salto_vertical import EvaluacionSaltoVerticalBase, EvaluacionSaltoVerticalCreateInterno, EvaluacionSaltoVerticalResponse
from app.utils.calculos import calcular_altura_salto, calcular_imc, calcular_potencia
from tests.unit.datos import EVALUACION_RESPUESTA, CLASIFICACION_RESPUESTA


@pytest.mark.parametrize('peso,talla,esperado', [('50.00', '1.75', '16.33'), ('75.00', '1.75', '24.49'),
    ('85.00', '1.75', '27.76'), ('100.00', '1.75', '32.65'), ('115.00', '1.75', '37.55'),
    ('130.00', '1.75', '42.45'), ('20.00', '2.50', '3.20'), ('300.00', '1.00', '300.00'),
    ('80.02', '2.00', '20.01'), ('73.98', '2.00', '18.50'), ('99.98', '2.00', '25.00')])
def test_imc_conocido_limites_y_half_up(peso, talla, esperado):
    datos = EvaluacionIMCBase(peso_kg=peso, talla_m=talla)
    resultado = calcular_imc(datos.peso_kg, datos.talla_m)
    assert resultado == Decimal(esperado) and resultado.as_tuple().exponent == -2
    interno = EvaluacionIMCCreateInterno(**datos.model_dump(), id_evaluacion=1, id_clasificacion=1, imc=resultado)
    assert interno.imc == resultado
    columna = EvaluacionIMC.__table__.c.imc.type
    assert (columna.precision, columna.scale) == (5, 2)


@pytest.mark.parametrize('pie,salto,esperado', [('220.0', '260.0', '40.0'),
    ('100.0', '100.1', '0.1'), ('350.0', '500.0', '150.0')])
def test_altura_desde_entradas_validadas(pie, salto, esperado):
    datos = EvaluacionSaltoVerticalBase(peso_kg='75.00', alcance_pie_cm=pie, alcance_salto_cm=salto)
    resultado = calcular_altura_salto(datos.alcance_pie_cm, datos.alcance_salto_cm)
    assert resultado == Decimal(esperado) and resultado.as_tuple().exponent == -1
    assert TypeAdapter(AlturaSalto).validate_python(resultado) == resultado


def test_altura_cuantiza_half_up_sin_validar_de_nuevo_escalas_de_entrada():
    assert calcular_altura_salto(Decimal('220.00'), Decimal('260.05')) == Decimal('40.1')
    # El futuro caller validará antes la escala pública; aquí se prueba el redondeo matemático.
    with pytest.raises(ValidationError):
        EvaluacionSaltoVerticalBase(peso_kg='75.00', alcance_pie_cm='220.0', alcance_salto_cm='260.05')


@pytest.mark.parametrize('peso,altura,esperado', [('60.00', '30.0', '2484.00'), ('75.00', '40.0', '3770.50'),
    ('80.00', '50.0', '4604.00'), ('90.00', '60.0', '5664.00'), ('75.05', '40.0', '3772.77'),
    ('300.00', '150.0', '20640.00')])
def test_potencia_sayers_y_half_up(peso, altura, esperado):
    resultado = calcular_potencia(Decimal(peso), Decimal(altura))
    assert resultado == Decimal(esperado) and resultado.as_tuple().exponent == -2
    interno = EvaluacionSaltoVerticalCreateInterno(id_evaluacion=1, id_autorizacion=1, peso_kg=peso,
        alcance_pie_cm='100.0', alcance_salto_cm=Decimal('100.0') + Decimal(altura),
        altura_salto_cm=altura, potencia_pico_w=resultado)
    assert interno.potencia_pico_w == resultado
    columna = EvaluacionSaltoVertical.__table__.c.potencia_pico_w.type
    assert (columna.precision, columna.scale) == (8, 2)


@pytest.mark.parametrize('peso,altura', [('20.00', '0.1'), ('20.00', '10.0'), ('-433', '357')])
def test_potencia_no_positiva_error_seguro_sin_corregir_signo(peso, altura):
    # El último par es un cero algebraico fuera del dominio físico, para la defensa de salida.
    with pytest.raises(AppError) as error:
        calcular_potencia(Decimal(peso), Decimal(altura))
    assert (error.value.status_code, error.value.code) == (422, 'ERROR_VALIDACION')
    assert 'Decimal' not in str(error.value)


@pytest.mark.parametrize('funcion,args', [(calcular_imc, (Decimal('75'), Decimal('1.75'))),
    (calcular_altura_salto, (Decimal('220'), Decimal('260'))),
    (calcular_potencia, (Decimal('75'), Decimal('40')))])
@pytest.mark.parametrize('posicion', [0, 1])
@pytest.mark.parametrize('invalido', [True, 75.0, Decimal('NaN'), Decimal('Infinity'), Decimal('-Infinity')])
def test_no_admite_booleanos_float_o_decimales_no_finitos(funcion, args, posicion, invalido):
    entrada = list(args)
    entrada[posicion] = invalido
    with pytest.raises(AppError) as error:
        funcion(*entrada)
    assert error.value.code == 'ERROR_VALIDACION'


def test_precision_local_sin_float_ni_modificar_contexto_del_invocante():
    with localcontext(prec=6, rounding=ROUND_DOWN) as contexto:
        contexto.traps[FloatOperation] = True
        assert calcular_imc(Decimal('80.02'), Decimal('2.00')) == Decimal('20.01')
        assert calcular_potencia(Decimal('75.05'), Decimal('40.0')) == Decimal('3772.77')
        assert calcular_altura_salto(Decimal('220'), Decimal('260.05')) == Decimal('40.1')
        assert getcontext().prec == 6 and getcontext().rounding == ROUND_DOWN


def test_resultados_compatibles_con_respuestas_existentes():
    imc = calcular_imc(Decimal('75.00'), Decimal('1.75'))
    respuesta = EvaluacionIMCResponse(id_evaluacion=1, evaluacion=EVALUACION_RESPUESTA,
        peso_kg='75.00', talla_m='1.75', imc=imc, id_clasificacion=1, clasificacion=CLASIFICACION_RESPUESTA)
    assert respuesta.imc == Decimal('24.49')
    altura = calcular_altura_salto(Decimal('220.0'), Decimal('260.0'))
    salto = EvaluacionSaltoVerticalResponse(id_evaluacion=1, id_autorizacion=1,
        evaluacion=dict(EVALUACION_RESPUESTA, id_tipo_evaluacion=2), peso_kg='75.00',
        alcance_pie_cm='220.0', alcance_salto_cm='260.0', altura_salto_cm=altura,
        potencia_pico_w=calcular_potencia(Decimal('75.00'), altura))
    assert salto.potencia_pico_w == Decimal('3770.50')
