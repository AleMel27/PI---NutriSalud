import type { ComparacionEmpresa, PuntoEstadistico, DashboardImc, Seguimiento } from '../../core/models/analitica.models';
import type { ChartPanel } from './chart-panel.component';

const green = '#16896c';
const teal = '#4a9ca4';
const colors = ['#75a7d3', green, '#d8a246', '#df8d54', '#cf6666', '#aa5050'];
export function clinicalNumber(value: number | string | null | undefined): number | null {
  if (value == null || (typeof value === 'string' && !value.trim())) return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}
function dateLabel(value: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?/.exec(value);
  return m ? `${m[3]}/${m[2]}/${m[1]}${m[4] ? ' '+m[4] : ''}` : value;
}
function line(title: string, subtitle: string, unit: string, labels: string[], series: { label: string; values: (number | null)[] }[]): ChartPanel {
  return { title, subtitle, type: 'line', unit, decimals: 2,
    empty: !series.some(s => s.values.some(v => v !== null)),
    data: { labels, datasets: series.map((s,i) => ({ label: s.label, data: s.values,
      borderColor: i ? teal : green, backgroundColor: i ? teal : green,
      pointRadius: 3, pointHoverRadius: 5, tension: 0, spanGaps: false, fill: false })) } };
}
export function metricCharts(title: string, unit: string, evolution: PuntoEstadistico[], companies: ComparacionEmpresa[]): ChartPanel[] {
  const points = [...evolution].sort((a,b) => a.desde.localeCompare(b.desde));
  const rows = [...companies];
  return [line(`Evolución de ${title}`, 'Promedio y mediana por período', unit,
    points.map(p => dateLabel(p.desde)), [
      {label:'Promedio',values:points.map(p => clinicalNumber(p.resumen.promedio))},
      {label:'Mediana',values:points.map(p => clinicalNumber(p.resumen.mediana))}]),
    {title:`${title} por empresa`, subtitle:'Promedio de las observaciones por empresa', type:'bar', horizontal:true, unit, decimals:2,
      empty: !rows.some(r => clinicalNumber(r.resumen.promedio) !== null),
      data:{labels:rows.map(r => r.razon_social),datasets:[{label:'Promedio',data:rows.map(r => clinicalNumber(r.resumen.promedio)),backgroundColor:green,borderRadius:5,maxBarThickness:32}]}}];
}
export function distributionChart(items: DashboardImc['clasificaciones']): ChartPanel {
  const rows = [...items].sort((a,b) => a.id_clasificacion-b.id_clasificacion);
  return {title:'Distribución por clasificación IMC',subtitle:'Cantidad de observaciones por clasificación',type:'doughnut',
    empty: !rows.some(r => r.cantidad > 0), data:{labels:rows.map(r => r.nombre),datasets:[{label:'Observaciones',data:rows.map(r => r.cantidad),backgroundColor:rows.map((_,i)=>colors[i%colors.length]),borderWidth:0,hoverOffset:5}]}};
}
export function individualCharts(d: Seguimiento): ChartPanel[] {
  const imc = [...d.serie_imc].sort((a,b)=>a.fecha_evaluacion.localeCompare(b.fecha_evaluacion)||a.id_evaluacion-b.id_evaluacion);
  const salto = [...d.serie_salto].sort((a,b)=>a.fecha_evaluacion.localeCompare(b.fecha_evaluacion)||a.id_evaluacion-b.id_evaluacion);
  const il = imc.map(x=>`${dateLabel(x.fecha_evaluacion)} · #${x.id_evaluacion}`);
  const sl = salto.map(x=>`${dateLabel(x.fecha_evaluacion)} · #${x.id_evaluacion}`);
  return [
    line('Evolución del IMC','Mediciones individuales','kg/m²',il,[{label:'IMC',values:imc.map(x=>clinicalNumber(x.imc))}]),
    line('Peso en evaluaciones IMC','Mediciones individuales','kg',il,[{label:'Peso',values:imc.map(x=>clinicalNumber(x.peso_kg))}]),
    line('Altura del salto','Mediciones individuales','cm',sl,[{label:'Altura',values:salto.map(x=>clinicalNumber(x.altura_salto_cm))}]),
    line('Potencia pico estimada','Mediciones individuales · Sayers','W',sl,[{label:'Potencia',values:salto.map(x=>clinicalNumber(x.potencia_pico_w))}]),
    line('Peso en evaluaciones de salto','Mediciones individuales','kg',sl,[{label:'Peso',values:salto.map(x=>clinicalNumber(x.peso_kg))}]),
  ];
}
