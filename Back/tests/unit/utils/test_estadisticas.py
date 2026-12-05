from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
import json

import numpy as np
import pandas as pd
import pytest

from app.utils.estadisticas import calcular_variacion,normalizar_json,resumir_valores


@pytest.mark.parametrize('datos',[[],(),np.array([],dtype=float),pd.Series([],dtype=float)])
def test_muestra_vacia_no_inventa_estadisticas(datos):
    salida=resumir_valores(datos)
    assert salida['cantidad']==0 and all(v is None for k,v in salida.items() if k!='cantidad')
    json.dumps(salida,allow_nan=False)


@pytest.mark.parametrize('valor',[7.125,Decimal('7.125'),np.float64(7.125)])
def test_una_observacion_redondea_solo_salida(valor):
    salida=resumir_valores([valor])
    assert salida['cantidad']==1 and salida['desviacion_estandar']==0
    assert all(v==7.13 for k,v in salida.items() if k not in ['cantidad','desviacion_estandar'])


@pytest.mark.parametrize('datos,media,mediana,desviacion,p25,p75',[
    ([1,2,3,4],2.5,2.5,1.12,1.75,3.25),
    ([10,20],15,15,5,12.5,17.5),
    ([5,5,5],5,5,0,5,5),
    ([-2,0,2],0,0,1.63,-1,1),
    ([Decimal('0.1'),Decimal('0.2'),Decimal('0.3')],.2,.2,.08,.15,.25),
])
def test_estadisticas_conocidas_y_poblacionales(datos,media,mediana,desviacion,p25,p75):
    salida=resumir_valores(datos)
    assert salida==dict(cantidad=len(datos),promedio=media,mediana=mediana,minimo=float(min(datos)),
        maximo=float(max(datos)),desviacion_estandar=desviacion,percentil_25=p25,percentil_50=mediana,percentil_75=p75)


def test_generador_se_consume_una_vez_sin_redondear_antes():
    salida=resumir_valores(v for v in [1.004,1.004,1.014])
    assert salida['promedio']==1.01  # Media1.007333, no media de valores redondeados1/1/1.01.


@pytest.mark.parametrize('datos',[None,'',{},pd.DataFrame(),[True],[np.bool_(False)],['1'],[None],
    [pd.NA],[pd.NaT],[float('nan')],[float('inf')],[-float('inf')],[Decimal('NaN')],[Decimal('sNaN')],
    [1+2j],np.array(1),np.array([[1,2]]),[Decimal('1E1000')]])
def test_entrada_invalida_no_se_reemplaza_por_cero(datos):
    with pytest.raises(ValueError):resumir_valores(datos)


def test_desbordamiento_derivado_se_rechaza():
    with pytest.raises(ValueError):resumir_valores([1e308,-1e308])
    with pytest.raises(ValueError):calcular_variacion(-1e308,1e308)


def test_no_modifica_array_ni_serie():
    array=np.array([3.,1.,2.]);original=array.copy()
    serie=pd.Series([3.,1.,2.],index=['c','a','b']);copia=serie.copy(deep=True)
    resumir_valores(array);resumir_valores(serie)
    assert array.tolist()==original.tolist()
    pd.testing.assert_series_equal(serie,copia)


@pytest.mark.parametrize('inicial,final,absoluta,porcentual',[
    (100,120,20,20),(1,4,3,300),(100,80,-20,-20),(0,5,5,None),(0,0,0,None),
    (-10,-5,5,-50),(None,None,None,None),(None,1,None,None),(1,None,None,None),
    (Decimal('2.15'),Decimal('2.45'),.3,13.95),
])
def test_variaciones_con_denominador_original(inicial,final,absoluta,porcentual):
    assert calcular_variacion(inicial,final)==dict(absoluta=absoluta,porcentual=porcentual)


@pytest.mark.parametrize('inicial,final',[(None,'invalido'),(True,2),(1,float('nan')),(float('inf'),2)])
def test_variaciones_invalidas_no_se_ocultan_como_faltantes(inicial,final):
    with pytest.raises(ValueError):calcular_variacion(inicial,final)


@pytest.mark.parametrize('valor',[np.nan,np.inf,-np.inf,pd.NA,pd.NaT,np.datetime64('NaT','ns'),np.timedelta64('NaT','ns'),
    Decimal('NaN'),Decimal('sNaN'),Decimal('Infinity')])
def test_normalizar_ausentes_y_no_finitos_a_null(valor):
    assert normalizar_json(valor) is None


def test_tipos_numpy_pandas_y_decimal_son_json_estricto():
    datos={'entero':np.int64(7),'real':np.float64(1.005),'decimal':Decimal('-1.005'),
        'booleano':np.bool_(True),'array':np.array([1.234,np.nan]),'cero_dim':np.array(2.345),
        'tupla':(np.int32(1),None),'indice':pd.Index([1,2]),'serie':pd.Series([1.2,pd.NA]),
        'grande':Decimal('1E40'),'texto':'dato sintético'}
    salida=normalizar_json(datos)
    assert salida==dict(entero=7,real=1.01,decimal=-1.01,booleano=True,array=[1.23,None],
        cero_dim=2.35,tupla=[1,None],indice=[1,2],serie=[1.2,None],grande=1e40,texto='dato sintético')
    json.dumps(salida,allow_nan=False)
    assert isinstance(salida['real'],float) and isinstance(salida['entero'],int)


def test_dataframe_no_mutado_y_sin_indice_implicito():
    tabla=pd.DataFrame({'valor':[1.234,np.nan],'fecha':[pd.Timestamp('2026-12-03'),pd.NaT]},index=[11,12])
    original=tabla.copy(deep=True)
    salida=normalizar_json(tabla)
    assert salida==[{'valor':1.23,'fecha':'2026-12-03T00:00:00'},{'valor':None,'fecha':None}]
    pd.testing.assert_frame_equal(tabla,original)
    json.dumps(salida,allow_nan=False)


@pytest.mark.parametrize('valor,esperado',[(date(2026,12,3),'2026-12-03'),
    (datetime(2026,12,3,10),'2026-12-03T10:00:00'),(np.datetime64('2026-12-03'),'2026-12-03T00:00:00'),
    (pd.Timestamp('2026-12-03T10:00:00+00:00'),'2026-12-03T10:00:00+00:00')])
def test_fechas_iso_sin_descartar_zonas(valor,esperado):
    assert normalizar_json(valor)==esperado


@pytest.mark.parametrize('valor',[timedelta(days=1),pd.Timedelta(days=1),np.timedelta64(1,'D')])
def test_duraciones_json(valor):assert normalizar_json(valor).startswith('P1D')


@pytest.mark.parametrize('valor',[{1:'dato'},pd.DataFrame([[1,2]],columns=['a','a']),pd.DataFrame([[1]],columns=[1])])
def test_no_perder_claves_o_columnas(valor):
    with pytest.raises(ValueError):normalizar_json(valor)


@pytest.mark.parametrize('valor',[object(),{1,2},1+2j,b'privado'])
def test_tipo_no_soportado_no_se_convierte_a_texto(valor):
    with pytest.raises(TypeError):normalizar_json(valor)


def test_subdesbordamiento_no_inventa_denominador_cero():
    with pytest.raises(ValueError):resumir_valores([Decimal('1E-400')])
    with pytest.raises(ValueError):calcular_variacion(Decimal('1E-400'),Decimal('2E-400'))
