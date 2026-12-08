import type { DashboardGeneral } from '../../core/models/dashboard.models';
import type { ChartPanel } from '../../shared/charts/chart-panel.component';

const green = '#16896c';
const teal = '#4a9ca4';
const gray = '#c9d6d0';
const amber = '#d8a246';
function donut(title: string, subtitle: string, labels: string[], values: number[], colors: string[]): ChartPanel {
  return { title, subtitle, type:'doughnut', empty: values.every(v => v === 0),
    data: { labels, datasets: [{ label:'Cantidad', data:values, backgroundColor:colors, borderWidth:0, hoverOffset:5 }] } };
}
export function dashboardCharts(d: DashboardGeneral): ChartPanel[] {
  const periods = [...d.por_periodo].sort((a,b) => a.desde.localeCompare(b.desde));
  const labels = periods.map(p => `${p.desde.slice(8,10)}/${p.desde.slice(5,7)}/${p.desde.slice(0,4)}`);
  const pct = d.notificaciones?.porcentaje_cumplimiento ?? null;
  const target = d.notificaciones?.meta_porcentaje ?? null;
  return [
    { title:'Evolución de evaluaciones', subtitle:'Evaluaciones y trabajadores únicos de cada período', type:'line', empty:periods.length === 0,
      data:{ labels, datasets:[
        { label:'Evaluaciones', data:periods.map(p=>p.evaluaciones), borderColor:green, backgroundColor:'#16896c18', fill:true, tension:.25, pointRadius:4 },
        { label:'Trabajadores únicos', data:periods.map(p=>p.trabajadores_unicos), borderColor:teal, backgroundColor:teal, tension:.25, pointRadius:4 },
      ] } },
    { title:'Evaluaciones por tipo', subtitle:'Total de evaluaciones del período', type:'bar', empty:d.por_tipo.length === 0 || d.por_tipo.every(p=>p.evaluaciones===0),
      data:{ labels:d.por_tipo.map(p=>p.tipo_evaluacion==='IMC'?'IMC':'Salto vertical'), datasets:[{label:'Evaluaciones',data:d.por_tipo.map(p=>p.evaluaciones),backgroundColor:[green,teal],borderRadius:6,maxBarThickness:72}] } },
    donut('Trabajadores','Estado actual del directorio',['Activos','Inactivos'],[d.actuales.trabajadores.activos,d.actuales.trabajadores.inactivos],[green,gray]),
    donut('Empresas','Estado actual de empresas',['Activas','Inactivas'],[d.actuales.empresas.activos,d.actuales.empresas.inactivos],[green,gray]),
    { title:'Verificación de correo', subtitle:'Estado actual de los correos registrados', type:'bar', horizontal:true,
      empty:d.actuales.correos.verificados===0 && d.actuales.correos.no_verificados===0,
      data:{ labels:['Verificados','Sin verificar'],datasets:[{label:'Trabajadores',data:[d.actuales.correos.verificados,d.actuales.correos.no_verificados],backgroundColor:[green,amber],borderRadius:6,maxBarThickness:36}] } },
    { title:'Notificaciones en plazo', subtitle:'Aceptación SMTP dentro de 300 segundos; no equivale a entrega al buzón', type:'bar', horizontal:true, percentage:true,
      empty:pct===null, emptyMessage:'No calculable con los datos disponibles.',
      data:{ labels:['Cumplimiento','Meta'],datasets:[{label:'Porcentaje',data:[pct,target],backgroundColor:[green,gray],borderRadius:6,maxBarThickness:36}] } },
  ];
}
