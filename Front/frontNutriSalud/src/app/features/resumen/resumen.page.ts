import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { EvaluationRecord } from '../../core/models/nutrisalud.models';
import { NutriSaludStateService } from '../../core/services/nutrisalud-state.service';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-resumen-page',
  standalone: true,
  imports: [RouterLink, IconComponent, AvatarComponent],
  templateUrl: './resumen.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ResumenPage {
  readonly state = inject(NutriSaludStateService);
  readonly todayLabel = new Intl.DateTimeFormat('es-ES', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  }).format(new Date());

  readonly selectedCompany = signal<string>('Todas las empresas');
  readonly selectedPeriod = signal<string>('Últimos 6 meses');
  readonly gridLines = [150, 100, 50, 0];

  readonly recentEvaluations = computed(() => {
    const company = this.selectedCompany();
    const records = this.state.evaluationHistory();
    const workers = this.state.workers();
    return records
      .filter((record) => {
        if (company === 'Todas las empresas') return true;
        return workers.find((worker) => worker.id === record.workerId)?.company === company;
      })
      .slice(0, 4);
  });

  workerFor(record: EvaluationRecord) {
    return this.state.workers().find((worker) => worker.id === record.workerId);
  }

  onCompanyChange(value: string): void {
    this.selectedCompany.set(value);
  }

  onPeriodChange(value: string): void {
    this.selectedPeriod.set(value);
  }
}
