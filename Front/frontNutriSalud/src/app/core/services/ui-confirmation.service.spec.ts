import { TestBed } from '@angular/core/testing';
import { ConfirmationService } from 'primeng/api';
import { UiConfirmationService } from './ui-confirmation.service';

describe('UiConfirmationService', () => {
  beforeEach(() => TestBed.configureTestingModule({ providers: [ConfirmationService, UiConfirmationService] }));
  it('resolves only after explicit acceptance', async () => {
    const service = TestBed.inject(UiConfirmationService);
    const result = service.ask('Confirmar', 'Mensaje', 'Aceptar');
    expect(await service.ask('Otra', 'Mensaje', 'Aceptar')).toBe(false);
    service.finish(true);
    expect(await result).toBe(true);
  });
  it('cancels on dismissal and permits another request', async () => {
    const service = TestBed.inject(UiConfirmationService);
    const result = service.ask('Confirmar', 'Mensaje', 'Aceptar');
    service.finish();
    expect(await result).toBe(false);
    const next = service.ask('Otra', 'Mensaje', 'Aceptar');
    service.finish(false);
    expect(await next).toBe(false);
  });
});
