import { dashboardCharts } from './dashboard-charts';
import type { DashboardGeneral } from '../../core/models/dashboard.models';

const fixture: DashboardGeneral = {
  fecha_corte:'2026-12-08T12:00:00', evaluaciones:2, trabajadores_unicos:1,
  actuales:{id_empresa:null,empresas:{activos:1,inactivos:0},trabajadores:{activos:3,inactivos:0},correos:{verificados:1,no_verificados:2}},
  filtros_historicos:{desde:null,hasta:null},
  por_tipo:[{tipo_evaluacion:'IMC',evaluaciones:1,trabajadores_unicos:1},{tipo_evaluacion:'SALTO_VERTICAL',evaluaciones:1,trabajadores_unicos:1}],
  por_periodo:[{desde:'2026-12-01T00:00:00',hasta:'2026-12-08T12:00:00',evaluaciones:2,trabajadores_unicos:1}],
  notificaciones:null,evaluaciones_sin_evidencia:0,
};
describe('dashboardCharts',()=>{
  it('usa conteos del contrato, sin inventar series por tipo y período',()=>{
    const p=dashboardCharts(fixture);
    expect(p[0].data.datasets[0].data).toEqual([2]);
    expect(p[0].data.datasets[1].data).toEqual([1]);
    expect(p[1].data.datasets[0].data).toEqual([1,1]);
    expect(p[4].data.datasets[0].data).toEqual([1,2]);
  });
  it('diferencia cumplimiento desconocido de cero medido',()=>{
    expect(dashboardCharts(fixture)[5].empty).toBe(true);
    const p=dashboardCharts({...fixture,notificaciones:{porcentaje_cumplimiento:0,meta_porcentaje:95}})[5];
    expect(p.empty).toBe(false);
    expect(p.data.datasets[0].data).toEqual([0,95]);
  });
});
