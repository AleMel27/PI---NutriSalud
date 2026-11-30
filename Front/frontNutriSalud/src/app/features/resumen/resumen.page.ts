import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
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

  readonly selectedCompany = signal<string>('Todas las empresas');
  readonly selectedPeriod = signal<string>('Últimos 6 meses');
  readonly gridLines = [150, 100, 50, 0];

  readonly visibleWorkers = computed(() => {
    const company = this.selectedCompany();
    const list = this.state.workers();
    if (company === 'Todas las empresas') return list.slice(0, 4);
    return list.filter((worker) => worker.company === company).slice(0, 4);
  });

  onCompanyChange(value: string): void {
    this.selectedCompany.set(value);
  }

  onPeriodChange(value: string): void {
    this.selectedPeriod.set(value);
  }
}
