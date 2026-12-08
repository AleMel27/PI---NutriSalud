import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { FormsModule } from '@angular/forms';
import { EstadoAutorizacionPipe } from '../../shared/pipes/estado-autorizacion.pipe';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { ClinicaService } from '../../core/services/clinica.service';
import { AdministracionService } from '../../core/services/administracion.service';
import { AuthService } from '../../core/services/auth.service';
import { Trabajador } from '../../core/models/administracion.models';
import { Detalle, EstadoMedico, ImcDatos, SaltoDatos } from '../../core/models/clinica.models';
import { apiErrorMessage } from '../../core/services/api-error';
import { ahoraLima, decimalValido, fechaApi } from '../../core/services/clinica-form';

@Component({ selector: 'app-evaluaciones-page', standalone: true, imports: [EstadoAutorizacionPipe, FormsModule, RouterLink], templateUrl: './evaluaciones.page.html', changeDetection: ChangeDetectionStrategy.OnPush })
export class EvaluacionesPage {
  private readonly api = inject(ClinicaService);
  private readonly feedback = inject(UiFeedbackService);
  private readonly admin = inject(AdministracionService);
  private readonly route = inject(ActivatedRoute);
  readonly auth = inject(AuthService);
  readonly workers = signal<Trabajador[]>([]);
  readonly worker = signal<Trabajador | null>(null);
  readonly status = signal<EstadoMedico | null>(null);
  readonly busy = signal(false);
  readonly ready = signal(false);
  readonly error = signal('');
  readonly result = signal<Detalle | null>(null);
  readonly original = signal<Detalle | null>(null);
  readonly saved = signal(false);
  type: 'imc' | 'jump' = 'imc';
  workerId = 0;
  weight = '';
  height = '';
  reach = '';
  jump = '';
  date = ahoraLima();
  notes = '';
  reason = '';
  search = '';
  readonly page = signal(1);
  readonly pages = signal(1);
  readonly editing = signal(false);
  async ngOnInit(): Promise<void> {
    const q = this.route.snapshot.queryParamMap;
    this.type = q.get('tipo') === 'jump' ? 'jump' : 'imc';
    const id = Number(q.get('corregir'));
    this.editing.set(id > 0);
    this.busy.set(true);
    try {
      if (id > 0) {
        const header = await this.api.evaluacion(id);
        const tipo = await this.api.tipo(header.id_tipo_evaluacion);
        this.type = tipo.codigo === 'IMC' ? 'imc' : 'jump';
        const detail = this.type === 'imc' ? await this.api.imc(id) : await this.api.salto(id);
        this.original.set(detail); this.workerId = header.id_trabajador;
        this.weight = String(detail.peso_kg); this.date = header.fecha_evaluacion; this.notes = header.observaciones ?? '';
        if ('imc' in detail) this.height = String(detail.talla_m);
        else { this.reach = String(detail.alcance_pie_cm); this.jump = String(detail.alcance_salto_cm); }
      } else this.workerId = Number(q.get('trabajador')) || 0;
      await this.fetchWorkers(1);
      if (this.workerId) await this.fetchWorker();
      this.ready.set(true);
    } catch (e) { this.error.set(apiErrorMessage(e)); }
    finally { this.busy.set(false); }
  }
  private async fetchWorkers(page: number): Promise<void> {
    const data = await this.admin.trabajadores({ page, size: 20, busqueda: this.search.trim() || undefined });
    this.workers.set(data.items); this.page.set(page); this.pages.set(data.total_pages || 1);
  }
  private async fetchWorker(): Promise<void> {
    this.worker.set(null); this.status.set(null);
    if (!this.workerId) return;
    const row = await this.admin.trabajador(this.workerId);
    this.worker.set(row);
    if (this.type === 'jump') this.status.set(await this.api.estado(row.id_trabajador));
  }
  async select(): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true); this.error.set(''); this.result.set(null);
    try { await this.fetchWorker(); } catch (e) { this.error.set(apiErrorMessage(e)); }
    finally { this.busy.set(false); }
  }
  async list(page = 1): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true); this.error.set('');
    try { await this.fetchWorkers(page); } catch (e) { this.error.set(apiErrorMessage(e)); }
    finally { this.busy.set(false); }
  }
  async setType(type: 'imc' | 'jump'): Promise<void> {
    if (this.editing() || this.busy() || this.saved()) return;
    this.type = type; await this.select();
  }
  async submit(): Promise<void> {
    const worker = this.worker(); const original = this.original();
    if (!worker || this.busy() || !this.ready() || this.saved() || (this.editing() && !original)) return;
    if (!original && (!worker.activo || !worker.correo_verificado || (this.type === 'jump' && this.status()?.estado !== 'AUTORIZADO'))) {
      this.error.set('El trabajador debe estar activo, tener correo verificado y contar con autorización vigente para salto.'); this.feedback.warn('El trabajador debe estar activo, tener correo verificado y contar con autorización vigente para salto.'); return;
    }
    if (!decimalValido(this.weight, 20, 300, 2) || (this.type === 'imc' && !decimalValido(this.height, 1, 2.5, 2)) ||
      (this.type === 'jump' && (!decimalValido(this.reach, 100, 350, 1) || !decimalValido(this.jump, 100, 500, 1) || Number(this.jump) <= Number(this.reach) || Number(this.jump) - Number(this.reach) > 150)) || !this.date || (original && !this.reason.trim())) {
      this.error.set('Revisa los límites, fecha y motivo de corrección.'); this.feedback.warn('Revisa los límites, fecha y motivo de corrección.'); return;
    }
    const common = { id_trabajador: worker.id_trabajador, fecha_evaluacion: fechaApi(this.date), peso_kg: this.weight };
    // En correcciones, el evaluador no recibe observaciones privadas: nunca las reemplaza.
    const observation = !original || this.auth.user()?.rol === 'MEDICO_OCUPACIONAL' ? { observaciones: this.notes.trim() || null } : {};
    this.busy.set(true); this.error.set('');
    try {
      if (this.type === 'imc') {
        const datos: ImcDatos = { ...common, ...observation, talla_m: this.height };
        if (original) { const { id_trabajador: _id, ...fields } = datos; this.result.set(await this.api.corregirImc(original.id_evaluacion, { ...fields, motivo_correccion: this.reason.trim() })); }
        else this.result.set(await this.api.crearImc(datos));
      } else {
        const datos: SaltoDatos = { ...common, ...observation, alcance_pie_cm: this.reach, alcance_salto_cm: this.jump };
        if (original) { const { id_trabajador: _id, ...fields } = datos; this.result.set(await this.api.corregirSalto(original.id_evaluacion, { ...fields, motivo_correccion: this.reason.trim() })); }
        else this.result.set(await this.api.crearSalto(datos));
      }
      this.saved.set(true);
      this.feedback.success(original ? 'Corrección guardada.' : 'Evaluación registrada.');
    } catch (e) { const msg = apiErrorMessage(e); this.error.set(msg); this.feedback.error(msg); }
    finally { this.busy.set(false); }
  }
  reset(): void { this.saved.set(false); this.result.set(null); this.weight = ''; this.height = ''; this.reach = ''; this.jump = ''; this.notes = ''; this.date = ahoraLima(); }
}
