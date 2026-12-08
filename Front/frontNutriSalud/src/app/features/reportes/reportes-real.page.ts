import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { AdministracionService } from '../../core/services/administracion.service';
import { AnaliticaService } from '../../core/services/analitica.service';
import { apiErrorMessage } from '../../core/services/api-error';
import { descargarJson, intervalo } from '../../core/services/analitica-form';
import { TipoReporte } from '../../core/models/analitica.models';
import { Empresa } from '../../core/models/administracion.models';
@Component({ selector: 'app-reportes-real-page', standalone: true, imports: [FormsModule], templateUrl: './reportes-real.page.html', changeDetection: ChangeDetectionStrategy.OnPush })
export class ReportesRealPage {
  private readonly auth = inject(AuthService);
  private readonly api = inject(AnaliticaService);
  private readonly feedback = inject(UiFeedbackService);
  private readonly admin = inject(AdministracionService);
  readonly medico = computed(() => this.auth.user()?.rol === 'MEDICO_OCUPACIONAL');
  readonly empresas = signal<Empresa[]>([]); readonly loading = signal(false); readonly error = signal(''); 
  tipo: TipoReporte = 'general'; empresa = 0; desde = ''; hasta = ''; periodo: 'dia' | 'mes' = 'mes';
  async ngOnInit(): Promise<void> { try { this.empresas.set(await this.admin.catalogoEmpresas()); } catch(e) { this.error.set(apiErrorMessage(e)); } }
  async descargar(): Promise<void> {
    if (this.loading()) return;
    this.error.set(''); 
    if (this.tipo !== 'general' && !this.medico()) { this.error.set('No tienes permisos para este reporte.'); return; }
    let fechas: ReturnType<typeof intervalo>;
    try { fechas = intervalo(this.desde, this.hasta); } catch(e) { this.error.set(e instanceof Error ? e.message : 'Período inválido.'); return; }
    this.loading.set(true);
    const tipo = this.tipo;
    try { const blob = await this.api.reporte(tipo, { ...fechas, id_empresa: this.empresa || undefined, periodo: this.periodo, modo: 'HISTORIAL' }); descargarJson(blob, `nutrisalud-${tipo}.json`); this.feedback.success('Reporte generado.'); }
    catch(e) { this.error.set(apiErrorMessage(e)); } finally { this.loading.set(false); }
  }
}
