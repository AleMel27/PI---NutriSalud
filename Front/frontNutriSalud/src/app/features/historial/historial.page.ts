import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { EvaluationRecord } from '../../core/models/nutrisalud.models';
import { NutriSaludStateService } from '../../core/services/nutrisalud-state.service';
import { IconComponent } from '../../shared/components/icon/icon.component';
import { downloadCsv } from '../../shared/utils/csv';

@Component({
  selector: 'app-historial-page',
  standalone: true,
  imports: [FormsModule, RouterLink, IconComponent],
  templateUrl: './historial.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class HistorialPage {
  readonly state = inject(NutriSaludStateService);
  readonly query = signal('');
  readonly typeFilter = signal<'Todas' | 'imc' | 'jump'>('Todas');

  readonly filteredRecords = computed(() => {
    const query = this.query().trim().toLowerCase();
    const type = this.typeFilter();
    return this.state.evaluationHistory().filter((record) => {
      const matchesQuery =
        !query ||
        `${record.workerName} ${record.classification} ${record.notes}`
          .toLowerCase()
          .includes(query);
      return matchesQuery && (type === 'Todas' || record.type === type);
    });
  });

  workerCompany(record: EvaluationRecord): string {
    return (
      this.state.workers().find((worker) => worker.id === record.workerId)?.company ??
      'Empresa no disponible'
    );
  }

  exportHistory(): void {
    const rows = [
      [
        'Trabajador',
        'Empresa',
        'Evaluación',
        'Resultado',
        'Clasificación',
        'Observaciones',
        'Correo enviado',
        'Fecha',
      ],
      ...this.filteredRecords().map((record) => [
        record.workerName,
        this.workerCompany(record),
        record.type === 'imc' ? 'IMC' : 'Salto vertical',
        record.value,
        record.classification,
        record.notes,
        record.notified ? 'Sí' : 'No',
        record.date,
      ]),
    ];
    downloadCsv('nutrisalud-historial-de-evaluaciones.csv', rows);
    this.state.notify('Historial descargado en formato CSV.');
  }
}
