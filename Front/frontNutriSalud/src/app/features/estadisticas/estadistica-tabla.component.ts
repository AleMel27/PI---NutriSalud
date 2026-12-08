import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { ResumenEstadistico, PuntoEstadistico, ComparacionEmpresa } from '../../core/models/analitica.models';
import { ChartPanelComponent } from '../../shared/charts/chart-panel.component';
import { metricCharts } from '../../shared/charts/clinical-charts';
@Component({
  selector: 'app-estadistica-tabla', standalone: true, imports: [DataTableComponent, ChartPanelComponent],
  templateUrl: './estadistica-tabla.component.html', changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EstadisticaTablaComponent {
  readonly titulo = input.required<string>();
  readonly unidad = input.required<string>();
  readonly resumen = input.required<ResumenEstadistico>();
  readonly evolucion = input.required<PuntoEstadistico[]>();
  readonly empresas = input.required<ComparacionEmpresa[]>();
  readonly panels = computed(() => metricCharts(this.titulo(), this.unidad(), this.evolucion(), this.empresas()));
}
