import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';
import { routes } from './app.routes';
import { NutriSaludStateService } from './core/services/nutrisalud-state.service';

describe('NutriSalud Angular App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter(routes)],
    }).compileComponents();
  });

  it('should create the root application', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('should expose all four routed feature tabs', () => {
    const shellRoute = routes[0];
    const childPaths = (shellRoute.children ?? []).map((r) => r.path);
    expect(childPaths).toContain('resumen');
    expect(childPaths).toContain('evaluaciones');
    expect(childPaths).toContain('trabajadores');
    expect(childPaths).toContain('reportes');
  });

  it('should save an evaluation and update worker metrics and notification', () => {
    const state = TestBed.inject(NutriSaludStateService);
    const beforeCount = state.monthlyEvaluationsCount();

    state.saveEvaluation({
      workerId: 'maria-gonzalez',
      type: 'imc',
      value: 23.1,
      classification: 'Rango saludable',
      notes: 'Control de prueba',
      sendEmail: true,
    });

    const updated = state.workers().find((w) => w.id === 'maria-gonzalez');
    expect(updated?.imc).toBe(23.1);
    expect(state.monthlyEvaluationsCount()).toBe(beforeCount + 1);
    expect(state.toastMessage()).toContain('María González');
    state.clearToast();
  });
});
