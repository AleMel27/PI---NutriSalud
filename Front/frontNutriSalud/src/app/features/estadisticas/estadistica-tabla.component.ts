import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { ResumenEstadistico, PuntoEstadistico, ComparacionEmpresa } from '../../core/models/analitica.models';
@Component({
  selector: 'app-estadistica-tabla', standalone: true, imports: [DataTableComponent],
  templateUrl: './estadistica-tabla.component.html', changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EstadisticaTablaComponent {
  readonly titulo = input.required<string>();
  readonly unidad = input.required<string>();
  readonly resumen = input.required<ResumenEstadistico>();
  readonly evolucion = input.required<PuntoEstadistico[]>();
  readonly empresas = input.required<ComparacionEmpresa[]>();
}
