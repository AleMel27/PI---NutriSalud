import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { App } from './app';
import { routes } from './app.routes';
import { NutriSaludStateService } from './core/services/nutrisalud-state.service';
import { ResumenPage } from './features/resumen/resumen.page';
import { ShellComponent } from './layout/shell/shell.component';
import { serializeCsv } from './shared/utils/csv';

describe('NutriSalud Angular App', () => {
  beforeEach(async () => {
    sessionStorage.removeItem('nutrisalud.access_token');
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
  });

  it('should create the root application', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('should expose all feature routes including the profile tab', () => {
    const shellRoute = routes[0];
    const childPaths = (shellRoute.children ?? []).map((r) => r.path);
    expect(childPaths).toContain('resumen');
    expect(childPaths).toContain('evaluaciones');
    expect(childPaths).toContain('trabajadores');
    expect(childPaths).toContain('reportes');
    expect(childPaths).toContain('historial');
    expect(childPaths).toContain('perfil');
  });

  it('should show the current date on the legacy summary page', () => {
    const fixture = TestBed.createComponent(ResumenPage);
    const expectedDate = new Intl.DateTimeFormat('es-ES', {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
    }).format(new Date());

    expect(fixture.componentInstance.todayLabel).toBe(expectedDate);
  });

  it('legacy demo: should derive notifications from workers needing follow-up', () => {
    const state = TestBed.inject(NutriSaludStateService);
    expect(state.notifications().map((worker) => worker.name)).toEqual([
      'Carlos Mendoza',
      'Diego Torres',
    ]);

    state.workers.update((workers) =>
      workers.map((worker) => ({ ...worker, status: 'Saludable' })),
    );
    expect(state.notifications()).toEqual([]);
  });

  it('should not show simulated notifications in the real shell', () => {
    const fixture = TestBed.createComponent(ShellComponent);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('.notification-list')).toBeNull();
    expect(fixture.nativeElement.querySelector('.notification-button')).toBeNull();
    expect(fixture.nativeElement.textContent).not.toContain('Dra. Valeria Ruiz');
  });

  it('legacy demo: should save an evaluation and update worker metrics and notification', () => {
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

  it('should serialize CSV values and neutralize spreadsheet formulas', () => {
    expect(
      serializeCsv([
        ['Nombre', 'Observación'],
        ['María González', 'Dice "hola", todo bien'],
        ['Carlos', '=HYPERLINK("https://example.com")'],
      ]),
    ).toBe(
      '"Nombre","Observación"\r\n"María González","Dice ""hola"", todo bien"\r\n"Carlos","\'=HYPERLINK(""https://example.com"")"',
    );
  });
});
