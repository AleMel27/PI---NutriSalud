import { TestBed } from '@angular/core/testing';
import { MessageService } from 'primeng/api';
import { UiFeedbackService } from './ui-feedback.service';

describe('UiFeedbackService', () => {
  beforeEach(() => TestBed.configureTestingModule({ providers: [MessageService, UiFeedbackService] }));

  it('emits a transient success message on the shared toast channel', () => {
    const received: unknown[] = [];
    const sub = TestBed.inject(MessageService).messageObserver.subscribe(message => received.push(message));
    TestBed.inject(UiFeedbackService).success('Registro creado.');
    expect(received).toEqual([{ key: 'nutrisalud-feedback', severity: 'success', summary: 'Operación exitosa', detail: 'Registro creado.', life: 4000, closable: true }]);
    sub.unsubscribe();
  });

  it('emits an informational message without claiming success', () => {
    const received: unknown[] = [];
    const sub = TestBed.inject(MessageService).messageObserver.subscribe(message => received.push(message));
    TestBed.inject(UiFeedbackService).info('Código solicitado.');
    expect(received).toEqual([{ key: 'nutrisalud-feedback', severity: 'info', summary: 'Información', detail: 'Código solicitado.', life: 5000, closable: true }]);
    sub.unsubscribe();
  });
  it('emits warning and error without success severity', () => {
    const received: unknown[] = [];
    const sub = TestBed.inject(MessageService).messageObserver.subscribe(message => received.push(message));
    const feedback = TestBed.inject(UiFeedbackService);
    feedback.warn('Fecha inválida', 'Vencimiento'); feedback.error('No disponible');
    expect(received).toEqual([
      { key: 'nutrisalud-feedback', severity: 'warn', summary: 'Vencimiento', detail: 'Fecha inválida', life: 5500, closable: true },
      { key: 'nutrisalud-feedback', severity: 'error', summary: 'No se pudo completar la operación', detail: 'No disponible', life: 6500, closable: true },
    ]);
    sub.unsubscribe();
  });
});
