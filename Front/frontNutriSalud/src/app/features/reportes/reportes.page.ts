import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { NutriSaludStateService } from '../../core/services/nutrisalud-state.service';
import { IconComponent } from '../../shared/components/icon/icon.component';
import { downloadCsv } from '../../shared/utils/csv';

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
      ...this.state
        .evaluationHistory()
        .map((record) => [
          record.workerName,
          this.state.workers().find((worker) => worker.id === record.workerId)?.company ?? '',
          record.type === 'imc' ? 'IMC' : 'Salto vertical',
          record.value,
          record.classification,
          record.notes,
          record.notified ? 'Sí' : 'No',
          record.date,
        ]),
    ];
    downloadCsv('nutrisalud-reporte-consolidado.csv', rows);
    this.state.notify('Reporte consolidado descargado.');
  }

  prepareReport(reportId: string, title: string): void {
    const workers = this.state.workers();
    let rows: (string | number)[][];
    let filename: string;

    switch (reportId) {
      case 'ejecutivo':
        filename = 'nutrisalud-reporte-ejecutivo.csv';
        rows = [
          ['Trabajador', 'Empresa', 'Área', 'Estado', 'IMC', 'Salto vertical (cm)', 'Fecha'],
          ...workers.map((worker) => [
            worker.name,
            worker.company,
            worker.role,
            worker.status,
            worker.imc,
            worker.jump,
            worker.date,
          ]),
        ];
        break;
      case 'prioritarios':
        filename = 'nutrisalud-seguimientos-prioritarios.csv';
        rows = [
          ['Trabajador', 'Empresa', 'Correo', 'Estado', 'IMC', 'Fecha'],
          ...workers
            .filter((worker) => worker.status !== 'Saludable')
            .map((worker) => [
              worker.name,
              worker.company,
              worker.email,
              worker.status,
              worker.imc,
              worker.date,
            ]),
        ];
        break;
      case 'comparativo': {
        filename = 'nutrisalud-comparativo-por-empresa.csv';
        const companies = Array.from(new Set(workers.map((worker) => worker.company)));
        rows = [
          [
            'Empresa',
            'Trabajadores',
            'IMC promedio',
            'Salto promedio (cm)',
            'Saludables',
            'En seguimiento',
            'Prioritarios',
          ],
          ...companies.map((company) => {
            const companyWorkers = workers.filter((worker) => worker.company === company);
            return [
              company,
              companyWorkers.length,
              this.average(companyWorkers.map((worker) => worker.imc)),
              this.average(companyWorkers.map((worker) => worker.jump)),
              companyWorkers.filter((worker) => worker.status === 'Saludable').length,
              companyWorkers.filter((worker) => worker.status === 'Seguimiento').length,
              companyWorkers.filter((worker) => worker.status === 'Prioritario').length,
            ];
          }),
        ];
        break;
      }
      default:
        this.state.notify(`No se pudo preparar el reporte «${title}».`);
        return;
    }

    downloadCsv(filename, rows);
    this.state.notify(`${title} descargado.`);
  }

  private average(values: number[]): number {
    if (values.length === 0) return 0;
    return Number((values.reduce((sum, value) => sum + value, 0) / values.length).toFixed(1));
  }
}
