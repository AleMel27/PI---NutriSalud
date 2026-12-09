import { Pipe, type PipeTransform } from '@angular/core';

@Pipe({name: 'civilDate', standalone: true, pure: true})
export class CivilDatePipe implements PipeTransform {
  transform(value: string | null | undefined): Date | null { return civilDate(value); }
}
export function civilDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?$/.exec(value);
  if (!match) return null;
  const [, y, m, d, h = '0', min = '0', sec = '0'] = match;
  const date = new Date(0);
  date.setFullYear(Number(y), Number(m) - 1, Number(d));
  date.setHours(Number(h), Number(min), Number(sec), 0);
  return date.getFullYear() === Number(y) && date.getMonth() === Number(m) - 1 && date.getDate() === Number(d) && date.getHours() === Number(h) && date.getMinutes() === Number(min) && date.getSeconds() === Number(sec) ? date : null;
}
export function civilString(value: Date | null | undefined, time: boolean): string {
  if (!value || !Number.isFinite(value.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  const day = `${String(value.getFullYear()).padStart(4, '0')}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
  return time ? `${day}T${pad(value.getHours())}:${pad(value.getMinutes())}:${pad(value.getSeconds())}` : day;
}
export function numberValue(value: string): number | null {
  if (!value.trim()) return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}
export function numberString(value: number | null | undefined): string {
  return typeof value === 'number' && Number.isFinite(value) ? String(value) : '';
}
