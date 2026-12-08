import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { map } from 'rxjs';

@Component({
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <header class="page-header compact">
      <div><p class="eyebrow">NutriSalud</p><h1>{{ modulo() }}</h1></div>
    </header>
    <section class="card" style="padding: 24px">
      <h2>Integración pendiente</h2>
      <p class="subtitle">Esta vista todavía no está conectada a la API. Los datos de demostración y las operaciones simuladas no están habilitados en la sesión real.</p>
    </section>
  `,
})
export class PendientePage {
  readonly modulo = toSignal(inject(ActivatedRoute).data.pipe(map((data) => String(data['modulo'] ?? 'Módulo'))),
    { initialValue: 'Módulo' });
}
