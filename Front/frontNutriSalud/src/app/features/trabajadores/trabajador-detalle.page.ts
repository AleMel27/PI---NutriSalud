import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { TabsModule } from 'primeng/tabs';
import { TagModule } from 'primeng/tag';
import { AdministracionService } from '../../core/services/administracion.service';
import { ClinicaService } from '../../core/services/clinica.service';
import { AnaliticaService } from '../../core/services/analitica.service';
import { AuthService } from '../../core/services/auth.service';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { apiErrorMessage } from '../../core/services/api-error';
import { Trabajador } from '../../core/models/administracion.models';
import { Decision, EstadoMedico, Evaluacion, TipoEvaluacion } from '../../core/models/clinica.models';
import { Seguimiento } from '../../core/models/analitica.models';
import { Paginated } from '../../core/models/api.models';
import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { EstadoAutorizacionPipe } from '../../shared/pipes/estado-autorizacion.pipe';
import { FechaLimaPipe } from '../../shared/pipes/fecha-lima.pipe';
import { IndividualChartsComponent } from '../../shared/charts/individual-charts.component';

@Component({ selector: 'app-trabajador-detalle', standalone: true,
  imports: [IndividualChartsComponent, RouterLink, TabsModule, TagModule, DataTableComponent, EstadoAutorizacionPipe, FechaLimaPipe],
  templateUrl: './trabajador-detalle.page.html', styleUrl: './trabajador-detalle.page.css',
  changeDetection: ChangeDetectionStrategy.OnPush })
export class TrabajadorDetallePage {
  private readonly route = inject(ActivatedRoute);
  private readonly admin = inject(AdministracionService);
  private readonly clinica = inject(ClinicaService);
  private readonly analitica = inject(AnaliticaService);
  private readonly auth = inject(AuthService);
  private readonly feedback = inject(UiFeedbackService);
  readonly medico = computed(() => this.auth.user()?.rol === 'MEDICO_OCUPACIONAL');
  readonly clinico = computed(() => this.medico() || this.auth.user()?.rol === 'EVALUADOR');
  readonly worker = signal<Trabajador | null>(null);
  readonly company = signal('');
  readonly status = signal<EstadoMedico | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly tabError = signal('');
  readonly tab = signal('autorizaciones');
  readonly tabBusy = signal(false);
  readonly decisions = signal<Decision[]>([]);
  readonly decisionPage = signal(1);
  readonly hasNext = signal(false);
  readonly evaluations = signal<Paginated<Evaluacion> | null>(null);
  readonly types = signal<TipoEvaluacion[]>([]);
  readonly follow = signal<Seguimiento | null>(null);
  private version = 0;
  private active = true;
  private timer?: ReturnType<typeof setInterval>;
  async ngOnInit(): Promise<void> {
    this.busy.set(true);
    try {
      const id = Number(this.route.snapshot.paramMap.get('id'));
      if (!Number.isSafeInteger(id) || id <= 0) { this.error.set('Identificador de trabajador inválido.'); return; }
      const w = await this.admin.trabajador(id);
      if (!this.active) return;
      this.worker.set(w);
      const [company, state] = await Promise.allSettled([this.admin.empresa(w.id_empresa), this.clinica.estado(id)]);
      if (!this.active) return;
      this.company.set(company.status === 'fulfilled' ? company.value.razon_social : 'Empresa no disponible');
      if (state.status === 'fulfilled') this.status.set(state.value);
      if (this.medico()) await this.selectTab('autorizaciones');
      else if (this.clinico()) await this.selectTab('evaluaciones');
      this.timer = setInterval(() => void this.refreshState(), 60000);
    } catch (e) { this.error.set(apiErrorMessage(e)); }
    finally { this.busy.set(false); }
  }
  ngOnDestroy(): void { this.active = false; this.version++; if (this.timer) clearInterval(this.timer); }
  async refreshState(): Promise<void> {
    const w = this.worker(); if (!w || !this.active) return;
    try { const state = await this.clinica.estado(w.id_trabajador); if (this.active) this.status.set(state); }
    catch { if (this.active) this.status.set(null); }
  }
  typeName(id: number): string { return this.types().find(t => t.id_tipo_evaluacion === id)?.nombre ?? 'Tipo no disponible'; }
  async selectTab(value: string | number | undefined): Promise<void> {
    if (value === undefined) return;
    if (value === 'autorizaciones' && !this.medico() || value === 'evaluaciones' && !this.clinico() || value === 'seguimiento' && !this.medico()) return;
    this.tab.set(String(value));
    await this.loadTab(1);
  }
  async loadTab(page: number): Promise<void> {
    const w = this.worker(), tab = this.tab(); if (!w || page < 1) return;
    if (tab === 'autorizaciones' && !this.medico() || tab === 'evaluaciones' && !this.clinico() || tab === 'seguimiento' && !this.medico()) return;
    const request = ++this.version;
    const current = () => this.active && request === this.version;
    this.tabBusy.set(true); this.tabError.set('');
    try {
      if (tab === 'autorizaciones') {
        const result = await this.clinica.decisiones(w.id_trabajador, page);
        // El contrato no contiene total: consultar siguiente página solo si hay 10 elementos.
        const next = result.autorizaciones.length === 10 ? await this.clinica.decisiones(w.id_trabajador, page+1) : null;
        if (current() && this.medico()) { this.decisions.set(result.autorizaciones); this.decisionPage.set(page); this.hasNext.set(!!next?.autorizaciones.length); }
      } else if (tab === 'evaluaciones') {
        const [result, types] = await Promise.all([this.clinica.historial(w.id_trabajador, page), this.clinica.tipos()]);
        if (current() && this.clinico()) { this.evaluations.set(result); this.types.set(types); }
      } else if (tab === 'seguimiento') {
        const result = await this.analitica.seguimiento(w.id_trabajador, {});
        if (current() && this.medico()) this.follow.set(result);
      }
    } catch (e) { if (current()) { const msg = apiErrorMessage(e); this.tabError.set(msg); this.feedback.error(msg); } }
    finally { if (current()) this.tabBusy.set(false); }
  }
}
