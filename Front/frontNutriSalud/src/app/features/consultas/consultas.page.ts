import { SelectModule } from 'primeng/select';
import { ButtonModule } from 'primeng/button';
import { InputTextModule } from 'primeng/inputtext';
import { TagModule } from 'primeng/tag';
import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { AnaliticaService } from '../../core/services/analitica.service';
import { apiErrorMessage } from '../../core/services/api-error';
import { AuditoriaResumen, NotificacionResumen } from '../../core/models/analitica.models';
import { Paginated } from '../../core/models/api.models';
@Component({ selector: 'app-consultas-page', standalone: true, imports: [DataTableComponent, SelectModule, ButtonModule, InputTextModule, TagModule, FormsModule], templateUrl: './consultas.page.html', styleUrl: '../../shared/data-table/table-filters.css', changeDetection: ChangeDetectionStrategy.OnPush })
export class ConsultasPage {
  private readonly api = inject(AnaliticaService);
  readonly esAuditoria = inject(ActivatedRoute).snapshot.data['auditoria'] === true;
  readonly auditorias = signal<Paginated<AuditoriaResumen> | null>(null);
  readonly notificaciones = signal<Paginated<NotificacionResumen> | null>(null);
  readonly loading = signal(false); readonly error = signal('');
  estado = ''; tipo = ''; accion = ''; entidad = '';
  readonly stateOptions = [{ label: 'Todos', value: '' }, ...['PENDIENTE', 'PROCESANDO', 'ENVIADO', 'ERROR', 'CANCELADO'].map(value => ({ label: this.stateLabel(value), value }))];
  readonly notificationTypes = [{ label: 'Todos', value: '' }, { label: 'Resultado', value: 'RESULTADO' }, { label: 'Corrección', value: 'CORRECCION' }];
  stateLabel(value: string): string { return value.charAt(0) + value.slice(1).toLowerCase(); }
  clearFilters(): void { this.estado = ''; this.tipo = ''; this.accion = ''; this.entidad = ''; void this.load(); }
  ngOnInit(): void { void this.load(); }
  async load(page = 1): Promise<void> {
    if (this.loading()) return;
    this.loading.set(true); this.error.set(''); this.auditorias.set(null); this.notificaciones.set(null);
    try {
      if (this.esAuditoria) this.auditorias.set(await this.api.auditorias({ page, size: 10, accion: this.accion.trim() || undefined, entidad: this.entidad.trim() || undefined }));
      else this.notificaciones.set(await this.api.notificaciones({ page, size: 10, estado: this.estado || undefined, tipo: this.tipo || undefined }));
    } catch(e) { this.error.set(apiErrorMessage(e)); } finally { this.loading.set(false); }
  }
}
