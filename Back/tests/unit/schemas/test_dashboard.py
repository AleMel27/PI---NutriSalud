from datetime import datetime,timedelta,timezone
import json

import pytest
from pydantic import ValidationError

from app.schemas import dashboard as d
from app.utils.estadisticas import resumir_valores

FECHA=datetime(2026,12,3,10)


def uno(valor=5):
    return dict(cantidad=1,promedio=valor,mediana=valor,minimo=valor,maximo=valor,desviacion_estandar=0,
        percentil_25=valor,percentil_50=valor,percentil_75=valor)


def cumplimiento():
    return dict(evaluaciones_registradas=12,evaluaciones_elegibles=10,plazo_vencido=8,plazo_abierto=2,
        notificadas_en_plazo=7,notificadas_en_plazo_abierto=1,incumplidas=2,porcentaje_cumplimiento=75)


def mediciones():
    return [dict(id_evaluacion=1,fecha_evaluacion=FECHA,peso_kg='70.00',imc='20.00'),
            dict(id_evaluacion=2,fecha_evaluacion=FECHA,peso_kg='77.00',imc='22.00')]


def seguimiento():
    serie=mediciones()
    return dict(id_trabajador=7,serie_imc=serie,primera_imc=serie[0],ultima_imc=serie[1],
        peso_imc=dict(absoluta=7,porcentual=10),imc=dict(absoluta=2,porcentual=10))


def test_filtros_reutilizan_http_fecha_y_enums():
    filtro=d.DashboardFiltros(id_empresa='1',id_trabajador='7',sexo='F',tipo_evaluacion='IMC',desde=FECHA,hasta=FECHA)
    assert filtro.id_empresa==1 and filtro.modo=='HISTORIAL'
    assert d.DashboardFiltros(modo='ULTIMA_HASTA_CORTE',hasta=FECHA).hasta==FECHA


@pytest.mark.parametrize('cambios',[dict(id_empresa=0),dict(id_trabajador=True),dict(sexo='X'),dict(tipo_evaluacion='OTRO'),
    dict(desde=FECHA,hasta=FECHA-timedelta(seconds=1)),dict(desde=FECHA.replace(tzinfo=timezone.utc)),
    dict(hasta=FECHA.replace(microsecond=1)),dict(modo='OTRO'),dict(modo='ULTIMA_HASTA_CORTE'),
    dict(modo='ULTIMA_HASTA_CORTE',desde=FECHA,hasta=FECHA),dict(rol='ADMINISTRADOR')])
def test_filtros_invalidos_sin_permisos(cambios):
    with pytest.raises(ValidationError):d.DashboardFiltros(**cambios)


@pytest.mark.parametrize('modelo,datos',[(d.DashboardGeneral,dict(fecha_corte=FECHA)),(d.DashboardIMC,{}),
    (d.DashboardSaltoVertical,{}),(d.SeguimientoIndividual,dict(id_trabajador=7)),(d.CumplimientoNotificaciones,{})])
def test_contratos_vacios_sin_estadisticas_ficticias(modelo,datos):
    salida=modelo(**datos)
    json.loads(salida.model_dump_json())
    if hasattr(salida,'peso_kg'):assert salida.peso_kg.promedio is None
    if hasattr(salida,'porcentaje_cumplimiento'):assert salida.porcentaje_cumplimiento is None


def test_resumen_acepta_salida_estadistica_y_redondeo():
    modelo=d.ResumenEstadistico(**resumir_valores([1,2,3,4]))
    assert modelo.desviacion_estandar==1.12 and modelo.percentil_50==modelo.mediana
    assert d.Variacion(absoluta=1.005,porcentual=-1.005).model_dump()==dict(absoluta=1.01,porcentual=-1.01)


@pytest.mark.parametrize('datos',[dict(cantidad=0,promedio=1),dict(cantidad=1),dict(uno(),cantidad=True),
    dict(uno(),desviacion_estandar=-1),dict(uno(),percentil_50=4),dict(uno(),promedio=6),
    dict(uno(),minimo=6),dict(uno(),cantidad=1,desviacion_estandar=1),dict(uno(),cantidad=1,maximo=6),
    dict(uno(),promedio=float('nan')),dict(uno(),mediana=float('inf')),dict(uno(),maximo=True)])
def test_resumen_incoherente_no_se_serializa(datos):
    with pytest.raises(ValidationError):d.ResumenEstadistico(**datos)


def test_cumplimiento_solo_cohorte_madura_y_recientes_aparte():
    modelo=d.CumplimientoNotificaciones(**cumplimiento())
    assert modelo.porcentaje_cumplimiento==75 and modelo.notificadas_en_plazo==7
    # Seis maduras aceptadas / ocho maduras, no siete/ocho ni siete/diez.
    reciente=d.CumplimientoNotificaciones(evaluaciones_registradas=1,evaluaciones_elegibles=1,
        plazo_abierto=1,notificadas_en_plazo=1,notificadas_en_plazo_abierto=1)
    assert reciente.porcentaje_cumplimiento is None


@pytest.mark.parametrize('cambios',[dict(evaluaciones_registradas=9),dict(plazo_abierto=3),
    dict(notificadas_en_plazo_abierto=3),dict(notificadas_en_plazo=0),dict(notificadas_en_plazo=10),
    dict(incumplidas=1),dict(porcentaje_cumplimiento=87.5),dict(meta_porcentaje=90),dict(plazo_vencido=True)])
def test_cumplimiento_incoherente_rechazado(cambios):
    with pytest.raises(ValidationError):d.CumplimientoNotificaciones(**dict(cumplimiento(),**cambios))


def test_estado_administrativo_no_recibe_filtros_clinicos():
    estado=d.EstadoAdministrativo(trabajadores=dict(activos=2,inactivos=1),correos=dict(verificados=1,no_verificados=2))
    assert estado.correos.verificados==1
    with pytest.raises(ValidationError):d.EstadoAdministrativo(sexo='M')
    with pytest.raises(ValidationError):d.EstadoAdministrativo(trabajadores=dict(activos=1))


def test_general_distingue_personas_de_evaluaciones():
    salida=d.DashboardGeneral(fecha_corte=FECHA,evaluaciones=3,trabajadores_unicos=2,
        por_tipo=[dict(tipo_evaluacion='IMC',evaluaciones=2,trabajadores_unicos=2),
                  dict(tipo_evaluacion='SALTO_VERTICAL',evaluaciones=1,trabajadores_unicos=1)])
    assert salida.trabajadores_unicos==2  # No sumar trabajadores de tipos que pueden solaparse.


@pytest.mark.parametrize('datos',[dict(evaluaciones=1,trabajadores_unicos=2),
    dict(evaluaciones=1,trabajadores_unicos=1,por_tipo=[]),dict(evaluaciones=2,trabajadores_unicos=1,por_tipo=[dict(tipo_evaluacion='IMC',evaluaciones=1,trabajadores_unicos=1)]*2),
    dict(evaluaciones=2,trabajadores_unicos=1,por_tipo=[dict(tipo_evaluacion='IMC',evaluaciones=2,trabajadores_unicos=2)])])
def test_general_incoherente(datos):
    with pytest.raises(ValidationError):d.DashboardGeneral(fecha_corte=FECHA,**datos)


def test_periodo_y_comparacion_identifican_muestra():
    assert d.EvaluacionesPeriodo(desde=FECHA,hasta=FECHA).evaluaciones==0
    punto=d.PuntoEstadistico(desde=FECHA,hasta=FECHA+timedelta(days=1),evaluaciones=1,trabajadores_unicos=1,resumen=uno())
    empresa=d.ComparacionEmpresa(id_empresa=1,razon_social='Empresa sintética',evaluaciones=1,trabajadores_unicos=1,resumen=uno())
    assert punto.resumen.cantidad==empresa.resumen.cantidad==1


@pytest.mark.parametrize('modelo,datos',[(d.EvaluacionesPeriodo,dict(desde=FECHA,hasta=FECHA,evaluaciones=1,trabajadores_unicos=1)),
    (d.EvaluacionesPeriodo,dict(desde=FECHA,hasta=FECHA-timedelta(days=1))),
    (d.PuntoEstadistico,dict(desde=FECHA,hasta=FECHA+timedelta(days=1),evaluaciones=1,trabajadores_unicos=1,resumen={})),
    (d.ComparacionEmpresa,dict(id_empresa=1,razon_social='Empresa',evaluaciones=1,trabajadores_unicos=1,resumen={}))])
def test_muestra_de_periodo_o_empresa_incoherente(modelo,datos):
    with pytest.raises(ValidationError):modelo(**datos)


def test_imc_distribucion_porcentajes_redondeados_no_deben_sumar_cien_exactos():
    resumen=resumir_valores([20,21,22])
    modelo=d.DashboardIMC(evaluaciones=3,trabajadores_unicos=2,peso_kg=resumen,imc=resumen,
        clasificaciones=[dict(id_clasificacion=i,nombre=f'Catálogo {i}',cantidad=1,porcentaje=33.33) for i in [1,2,3]])
    assert sum(f.porcentaje for f in modelo.clasificaciones)==99.99


@pytest.mark.parametrize('cambios',[dict(filtros=dict(tipo_evaluacion='SALTO_VERTICAL')),dict(peso_kg={}),
    dict(clasificaciones=[]),dict(clasificaciones=[dict(id_clasificacion=1,nombre='Catálogo',cantidad=1,porcentaje=99)])])
def test_imc_incoherente(cambios):
    datos=dict(evaluaciones=1,trabajadores_unicos=1,peso_kg=uno(),imc=uno(),
        clasificaciones=[dict(id_clasificacion=1,nombre='Catálogo',cantidad=1,porcentaje=100)])
    with pytest.raises(ValidationError):d.DashboardIMC(**dict(datos,**cambios))


def test_salto_sin_clasificaciones_inventadas():
    salida=d.DashboardSaltoVertical(evaluaciones=1,trabajadores_unicos=1,altura_salto_cm=uno(30),potencia_pico_w=uno(2000))
    assert 'clasificaciones' not in salida.model_dump()
    with pytest.raises(ValidationError):d.DashboardSaltoVertical(filtros=dict(tipo_evaluacion='IMC'))
    with pytest.raises(ValidationError):d.DashboardSaltoVertical(evaluaciones=1,trabajadores_unicos=1)


def test_seguimiento_tie_fecha_ordena_id_y_no_interpreta_cambios():
    salida=d.SeguimientoIndividual(**seguimiento())
    assert salida.ultima_imc.id_evaluacion==2 and salida.peso_imc.porcentual==10
    assert salida.peso_salto.absoluta is None
    assert 'mejora' not in salida.model_dump_json() and 'diagnostico' not in salida.model_dump_json()


@pytest.mark.parametrize('caso',['trabajador','modo','mezcla','orden','duplicado','tipo','desde','hasta','extremo','variacion'])
def test_seguimiento_incoherente(caso):
    datos=seguimiento()
    if caso=='trabajador':datos['filtros']=dict(id_trabajador=8)
    if caso=='modo':datos['filtros']=dict(modo='ULTIMA_EN_PERIODO')
    if caso=='mezcla':datos['serie_salto']=[dict(id_evaluacion=1,fecha_evaluacion=FECHA,peso_kg=70,altura_salto_cm=30,potencia_pico_w=2000)]
    if caso=='orden':datos['serie_imc']=list(reversed(datos['serie_imc']))
    if caso=='duplicado':datos['serie_imc']=[datos['serie_imc'][0]]*2
    if caso=='tipo':datos['filtros']=dict(tipo_evaluacion='SALTO_VERTICAL')
    if caso=='desde':datos['filtros']=dict(desde=FECHA+timedelta(seconds=1))
    if caso=='hasta':datos['filtros']=dict(hasta=FECHA)
    if caso=='extremo':datos['ultima_imc']=datos['primera_imc']
    if caso=='variacion':datos['imc']=dict(absoluta=2,porcentual=99)
    with pytest.raises(ValidationError):d.SeguimientoIndividual(**datos)


def test_seguimiento_salto_y_denominador_cero_conservan_historico():
    serie=[dict(id_evaluacion=3,fecha_evaluacion=FECHA,peso_kg=70,altura_salto_cm=30,potencia_pico_w=0),
           dict(id_evaluacion=4,fecha_evaluacion=FECHA+timedelta(days=1),peso_kg=77,altura_salto_cm=36,potencia_pico_w=2000)]
    salida=d.SeguimientoIndividual(id_trabajador=7,serie_salto=serie,primera_salto=serie[0],ultima_salto=serie[1],
        peso_salto=dict(absoluta=7,porcentual=10),altura_salto=dict(absoluta=6,porcentual=20),
        potencia_pico=dict(absoluta=2000,porcentual=None))
    assert salida.potencia_pico.porcentual is None


@pytest.mark.parametrize('campo',['dni','correo','observaciones','reserva_token','password'])
def test_privacidad_contratos_rechaza_campos_ajenos(campo):
    with pytest.raises(ValidationError):d.EstadoAdministrativo(**{campo:'dato no permitido'})
    with pytest.raises(ValidationError):d.MedicionIMC(**dict(mediciones()[0],**{campo:'dato no permitido'}))


def test_admin_schema_no_contiene_mediciones_clinicas():
    esquema=json.dumps(d.EstadoAdministrativo.model_json_schema())
    for campo in ['id_trabajador','id_evaluacion','peso_kg','imc','potencia_pico_w','observaciones','dni']:
        assert campo not in esquema


def test_evaluaciones_positivas_exigen_trabajadores():
    with pytest.raises(ValidationError):
        d.DashboardSaltoVertical(evaluaciones=1,trabajadores_unicos=0,altura_salto_cm=uno(30),potencia_pico_w=uno(2000))
