export function optionalText(value: string | null): string | null {
  return value?.trim() || null;
}
export function boolFilter(value: string): boolean | undefined {
  return value === '' ? undefined : value === 'true';
}
export function peruToday(): string {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date());
  const get = (type: string) => parts.find(p => p.type === type)?.value ?? '';
  return `${get('year')}-${get('month')}-${get('day')}`;
}
