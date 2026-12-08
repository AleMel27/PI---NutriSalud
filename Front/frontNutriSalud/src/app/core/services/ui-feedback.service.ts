import { Injectable, inject } from '@angular/core';
import { MessageService } from 'primeng/api';

@Injectable()
export class UiFeedbackService {
  private readonly messages = inject(MessageService);

  success(detail: string): void {
    this.messages.add({ key: 'nutrisalud-feedback', severity: 'success', summary: 'Operación exitosa', detail, life: 4000, closable: true });
  }

  info(detail: string): void {
    this.messages.add({ key: 'nutrisalud-feedback', severity: 'info', summary: 'Información', detail, life: 5000, closable: true });
  }

  warn(detail: string, summary = 'Revisa los datos'): void {
    this.messages.add({ key: 'nutrisalud-feedback', severity: 'warn', summary, detail, life: 5500, closable: true });
  }

  error(detail: string): void {
    this.messages.add({ key: 'nutrisalud-feedback', severity: 'error', summary: 'No se pudo completar la operación', detail, life: 6500, closable: true });
  }

  clear(): void { this.messages.clear('nutrisalud-feedback'); }
}
