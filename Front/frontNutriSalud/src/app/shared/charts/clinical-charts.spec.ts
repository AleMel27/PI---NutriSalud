import { clinicalNumber, metricCharts, distributionChart, individualCharts } from './clinical-charts';
import type { PuntoEstadistico, Seguimiento } from '../../core/models/analitica.models';
const point: PuntoEstadistico = {desde:'2026-12-01T00:00:00',hasta:'2027-01-01T00:00:00',evaluaciones:0,trabajadores_unicos:0,resumen:{cantidad:0,promedio:null,mediana:null,minimo:null,maximo:null,desviacion_estandar:null,percentil_25:null,percentil_50:null,percentil_75:null}};
const variation = {absoluta:null,porcentual:null};
const fixture: Seguimiento = {id_trabajador:1,filtros:{},serie_imc:[],serie_salto:[],primera_imc:null,ultima_imc:null,primera_salto:null,ultima_salto:null,peso_imc:variation,peso_salto:variation,imc:variation,altura_salto:variation,potencia_pico:variation};
describe('clinical charts',()=>{
  it('conserva cero, convierte decimales y no inventa datos ausentes',()=>{
    expect([clinicalNumber(null),clinicalNumber(''),clinicalNumber('24.49'),clinicalNumber(0)]).toEqual([null,null,24.49,0]);
    const panels=metricCharts('IMC','kg/m²',[point],[]);
    expect(panels[0].empty).toBe(true);
    expect(panels[0].data.datasets[0].data).toEqual([null]);
    expect(panels[1].empty).toBe(true);
  });
  it('usa las cantidades de clasificación devueltas',()=>{
    const p=distributionChart([{id_clasificacion:2,nombre:'Peso normal',cantidad:1,porcentaje:100}]);
    expect(p.empty).toBe(false);expect(p.data.datasets[0].data).toEqual([1]);
  });
  it('ordena mediciones y conserva unidades separadas',()=>{
    const a={id_evaluacion:1,fecha_evaluacion:'2026-12-08T10:00:00',peso_kg:'75.00',imc:'24.49'};
    const b={id_evaluacion:2,fecha_evaluacion:'2026-12-09T10:00:00',peso_kg:'74.00',imc:'24.16'};
    const p=individualCharts({...fixture,serie_imc:[b,a]});
    expect(p[0].data.datasets[0].data).toEqual([24.49,24.16]);
    expect(p[1].unit).toBe('kg');expect(p[2].empty).toBe(true);
  });
});
