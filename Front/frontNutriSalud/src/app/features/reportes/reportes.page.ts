import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { NutriSaludStateService } from '../../core/services/nutrisalud-state.service';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-reportes-page',
  standalone: true,
  imports: [IconComponent],
  templateUrl: './reportes.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ReportesPage {
  readonly state = inject(NutriSaludStateService);

  generateConsolidatedReport(): void {
    this.state.notify('Reporte consolidado generado correctamente.');
  }

  prepareReport(title: string): void {
    this.state.notify(`${title} preparado para descarga.`);
  }
}
