import { FiltrosAnalitica } from '../models/analitica.models';
import { ahoraLima, fechaApi } from './clinica-form';
export function intervalo(desde: string, hasta: string): Pick<FiltrosAnalitica, 'desde' | 'hasta'> {
  const d = desde ? fechaApi(desde) : undefined;
  const h = hasta ? fechaApi(hasta) : undefined;
  const now = ahoraLima();
  if ((d && d > now) || (h && h > now) || (d && h && d >= h)) throw new Error('Revisa las fechas: el fin es exclusivo y no debe superar la hora actual de Lima.');
  return { desde: d, hasta: h };
}
export function descargarJson(blob: Blob, nombre: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = nombre; document.body.appendChild(a);
  try { a.click(); } finally { a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000); }
}
