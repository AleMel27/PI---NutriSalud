import { Pipe, PipeTransform } from '@angular/core';

@Pipe({ name: 'estadoAutorizacion', standalone: true })
export class EstadoAutorizacionPipe implements PipeTransform {
  transform(value: string | null | undefined): string {
    switch (value) {
      case 'AUTORIZADO': return 'Autorizado';
      case 'NO_AUTORIZADO': return 'No autorizado';
      case 'VENCIDO': return 'Vencido';
      case 'PENDIENTE': return 'Pendiente';
      default: return value || 'Sin consultar';
    }
  }
}
