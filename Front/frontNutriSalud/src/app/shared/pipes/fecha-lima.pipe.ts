import { Pipe, PipeTransform } from '@angular/core';

@Pipe({ name: 'fechaLima', standalone: true })
export class FechaLimaPipe implements PipeTransform {
  transform(value: string | null | undefined, fallback = 'Sin vencimiento'): string {
    if (!value) return fallback;
    // La API entrega fechas locales de Perú sin offset. No reinterpretar como UTC.
    const parts = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?$/.exec(value);
    if (!parts) return value;
    return `${parts[3]}/${parts[2]}/${parts[1]} ${parts[4]}:${parts[5]}`;
  }
}
