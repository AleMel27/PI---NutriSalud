// La API recibe horas operacionales de Lima sin offset ni milisegundos.
export function ahoraLima(): string {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' }).formatToParts(new Date());
  const get = (key: string) => parts.find(p => p.type === key)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')}T${get('hour')}:${get('minute')}:${get('second')}`;
}
export function fechaApi(value: string): string {
  return value.length === 16 ? value + ':00' : value;
}
export function decimalValido(value: string, min: number, max: number, escala: number): boolean {
  return new RegExp(`^[0-9]+(?:\\.[0-9]{1,${escala}})?$`).test(value) && Number(value) >= min && Number(value) <= max;
}
