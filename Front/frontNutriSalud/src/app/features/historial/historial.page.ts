import { SelectModule } from 'primeng/select';
import { ButtonModule } from 'primeng/button';
import { InputTextModule } from 'primeng/inputtext';
import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ClinicaService } from '../../core/services/clinica.service';
import { AdministracionService } from '../../core/services/administracion.service';
import { Evaluacion, Detalle, TipoEvaluacion } from '../../core/models/clinica.models';
import { Paginated } from '../../core/models/api.models';
import { apiErrorMessage } from '../../core/services/api-error';
import { fechaApi } from '../../core/services/clinica-form';

@Component({ selector: 'app-historial-page', standalone: true, imports: [DataTableComponent, SelectModule, ButtonModule, InputTextModule, FormsModule, RouterLink], templateUrl: './historial.page.html', styleUrl: '../../shared/data-table/table-filters.css', changeDetection: ChangeDetectionStrategy.OnPush })
export class HistorialPage {
  private readonly api = inject(ClinicaService);
  private readonly admin = inject(AdministracionService);
  readonly data = signal<Paginated<Evaluacion> | null>(null);
  readonly types = signal<TipoEvaluacion[]>([]);
  readonly names = signal<Record<number, string>>({});
  readonly detail = signal<Detalle | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  workerId: number | null = null;
  typeId = 0;
  desde = '';
  hasta = '';
  readonly typeOptions = computed(() => [{ label: 'Todos', value: 0 }, ...this.types().map(t => ({ label: t.nombre, value: t.id_tipo_evaluacion }))]);
  clearFilters(): void { this.workerId = null; this.typeId = 0; this.desde = ''; this.hasta = ''; void this.load(); }
  async ngOnInit(): Promise<void> {
    this.busy.set(true);
    try { this.types.set(await this.api.tipos()); }
    catch (e) { this.error.set(apiErrorMessage(e)); return; }
    finally { this.busy.set(false); }
    await this.load();
  }
  typeName(id: number): string { return this.types().find(t => t.id_tipo_evaluacion === id)?.nombre ?? `Tipo ${id}`; }
  async load(page = 1): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true); this.error.set(''); this.data.set(null); this.detail.set(null);
    try {
      const result = await this.api.evaluaciones({ page, size: 10, id_trabajador: this.workerId || undefined, id_tipo_evaluacion: this.typeId || undefined, desde: this.desde ? fechaApi(this.desde) : undefined, hasta: this.hasta ? fechaApi(this.hasta) : undefined });
      const names: Record<number, string> = {};
      await Promise.all([...new Set(result.items.map(r => r.id_trabajador))].map(async id => { const w = await this.admin.trabajador(id); names[id] = `${w.nombres} ${w.apellidos}`; }));
      this.names.set(names); this.data.set(result);
    } catch (e) { this.error.set(apiErrorMessage(e)); }
    finally { this.busy.set(false); }
  }
  async open(row: Evaluacion): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true); this.detail.set(null); this.error.set('');
    try {
      const type = this.types().find(t => t.id_tipo_evaluacion === row.id_tipo_evaluacion) ?? await this.api.tipo(row.id_tipo_evaluacion);
      this.detail.set(type.codigo === 'IMC' ? await this.api.imc(row.id_evaluacion) : await this.api.salto(row.id_evaluacion));
    } catch (e) { this.error.set(apiErrorMessage(e)); }
    finally { this.busy.set(false); }
  }
}
