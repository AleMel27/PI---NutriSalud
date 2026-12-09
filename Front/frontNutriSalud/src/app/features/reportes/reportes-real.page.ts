import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { SelectModule } from 'primeng/select';
import { ButtonModule } from 'primeng/button';
import { InputTextModule } from 'primeng/inputtext';
import { AuthService } from '../../core/services/auth.service';
import { AdministracionService } from '../../core/services/administracion.service';
import { AnaliticaService } from '../../core/services/analitica.service';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { apiErrorMessage } from '../../core/services/api-error';
import { descargarJson, intervalo } from '../../core/services/analitica-form';
import { TipoReporte } from '../../core/models/analitica.models';
import { Empresa } from '../../core/models/administracion.models';

type Tipo = TipoReporte | 'seguimiento';
type Formato = 'pdf' | 'xlsx' | 'json';

@Component({ selector: 'app-reportes-real-page', standalone: true,
  imports: [FormsModule, SelectModule, ButtonModule, InputTextModule],
  templateUrl: './reportes-real.page.html', styleUrl: './reportes-real.page.css',
  changeDetection: ChangeDetectionStrategy.OnPush })
export class ReportesRealPage {
  private readonly auth = inject(AuthService);
  private readonly api = inject(AnaliticaService);
  private readonly admin = inject(AdministracionService);
  private readonly feedback = inject(UiFeedbackService);
  readonly medico = computed(() => this.auth.user()?.rol === 'MEDICO_OCUPACIONAL');
  readonly empresas = signal<Empresa[]>([]);
  readonly loading = signal(false);
  readonly error = signal('');
  readonly tipos = computed(() => [{ label: 'Resumen general', value: 'general' }, ...(this.medico() ? [
    { label: 'Evaluaciones de IMC', value: 'imc' }, { label: 'Salto vertical', value: 'salto-vertical' },
    { label: 'Seguimiento individual', value: 'seguimiento' }] : [])]);
  readonly companyOptions = computed(() => [{ label: 'Todas', value: 0 }, ...this.empresas().map(e => ({ label: e.razon_social, value: e.id_empresa }))]);
  readonly periodos = [{ label: 'Mes', value: 'mes' }, { label: 'Día', value: 'dia' }];
  readonly formatos = [{ label: 'PDF', value: 'pdf' }, { label: 'Excel (.xlsx)', value: 'xlsx' }, { label: 'JSON', value: 'json' }];
  tipo: Tipo = 'general'; empresa = 0; desde = ''; hasta = ''; periodo: 'dia' | 'mes' = 'mes'; formato: Formato = 'pdf'; trabajador = '';
  async ngOnInit(): Promise<void> {
    try { this.empresas.set(await this.admin.catalogoEmpresas()); }
    catch(e) { const msg = apiErrorMessage(e); this.error.set(msg); this.feedback.error(msg); }
  }
  cambioTipo(): void { this.error.set(''); if (this.tipo === 'seguimiento' && this.formato === 'json') this.formato = 'pdf'; }
  formatosDisponibles() { return this.tipo === 'seguimiento' ? this.formatos.filter(f => f.value !== 'json') : this.formatos; }
  private warn(msg: string): void { this.error.set(msg); this.feedback.warn(msg); }
  async descargar(): Promise<void> {
    if (this.loading()) return;
    this.error.set('');
    const rol = this.auth.user()?.rol;
    const tipo = this.tipo, formato = this.formato;
    if (rol !== 'ADMINISTRADOR' && rol !== 'MEDICO_OCUPACIONAL' || tipo !== 'general' && !this.medico()) { this.warn('No tienes permisos para este reporte.'); return; }
    const id = Number(this.trabajador);
    if (tipo === 'seguimiento' && (!/^[0-9]+$/.test(this.trabajador) || !Number.isSafeInteger(id) || id <= 0 || formato === 'json')) { this.warn('Indica un identificador de trabajador válido y selecciona PDF o Excel.'); return; }
    let fechas: ReturnType<typeof intervalo>;
    try { fechas = intervalo(this.desde, this.hasta); }
    catch(e) { this.warn(e instanceof Error ? e.message : 'Período inválido.'); return; }
    this.loading.set(true);
    try {
      const filtros = { ...fechas, id_empresa: this.empresa || undefined, periodo: this.periodo, modo: 'HISTORIAL' as const };
      const blob = tipo === 'seguimiento'
        ? await this.api.reporteSeguimiento(id, fechas, formato as 'pdf' | 'xlsx')
        : await this.api.reporte(tipo, filtros, formato);
      descargarJson(blob, `nutrisalud-${tipo}.${formato}`);
      this.feedback.success('Reporte generado.');
    } catch(e) {
      let msg = apiErrorMessage(e);
      if (e instanceof HttpErrorResponse && e.error instanceof Blob) {
        try { const detail = JSON.parse(await e.error.text()); if (typeof detail.message === 'string') msg = detail.message; } catch { /* mensaje seguro original */ }
      }
      this.error.set(msg); this.feedback.error(msg);
    } finally { this.loading.set(false); }
  }
}
