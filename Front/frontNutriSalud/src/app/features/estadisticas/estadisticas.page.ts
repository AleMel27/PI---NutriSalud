import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { SelectModule } from 'primeng/select';
import { InputTextModule } from 'primeng/inputtext';
import { ButtonModule } from 'primeng/button';
import { FormsModule } from '@angular/forms';
import { AdministracionService } from '../../core/services/administracion.service';
import { AnaliticaService } from '../../core/services/analitica.service';
import { apiErrorMessage } from '../../core/services/api-error';
import { intervalo } from '../../core/services/analitica-form';
import { Empresa, Trabajador } from '../../core/models/administracion.models';
import { DashboardImc, DashboardSalto, Seguimiento, FiltrosAnalitica } from '../../core/models/analitica.models';
import { EstadisticaTablaComponent } from './estadistica-tabla.component';
import { ChartPanelComponent } from '../../shared/charts/chart-panel.component';
import { IndividualChartsComponent } from '../../shared/charts/individual-charts.component';
import { distributionChart } from '../../shared/charts/clinical-charts';
@Component({ selector: 'app-estadisticas-page', standalone: true, imports: [ChartPanelComponent, IndividualChartsComponent, SelectModule, InputTextModule, ButtonModule, DataTableComponent, FormsModule, EstadisticaTablaComponent], templateUrl: './estadisticas.page.html', styleUrl: '../../shared/data-table/table-filters.css', changeDetection: ChangeDetectionStrategy.OnPush })
export class EstadisticasPage {
  private readonly api = inject(AnaliticaService);
  private readonly admin = inject(AdministracionService);
  readonly empresas = signal<Empresa[]>([]);
  readonly trabajadores = signal<Trabajador[]>([]);
  readonly imc = signal<DashboardImc | null>(null);
  readonly distribution = computed(() => { const d = this.imc(); return d ? distributionChart(d.clasificaciones) : null; });
  readonly salto = signal<DashboardSalto | null>(null);
  readonly seguimiento = signal<Seguimiento | null>(null);
  readonly loading = signal(false);
  readonly searching = signal(false);
  readonly error = signal('');
  readonly searchError = signal('');
  tipo: 'imc' | 'salto-vertical' | 'seguimiento' = 'imc';
  empresa = 0; trabajador = 0; busqueda = ''; desde = ''; hasta = '';
  modo: 'HISTORIAL' | 'ULTIMA_EN_PERIODO' = 'HISTORIAL'; periodo: 'dia' | 'mes' = 'mes';
  readonly tipos = [{label:'IMC',value:'imc'}, {label:'Salto vertical',value:'salto-vertical'}, {label:'Seguimiento individual',value:'seguimiento'}];
  readonly muestras = [{label:'Todas las evaluaciones',value:'HISTORIAL'}, {label:'Última por trabajador en el período',value:'ULTIMA_EN_PERIODO'}];
  readonly periodos = [{label:'Mes',value:'mes'}, {label:'Día',value:'dia'}];
  empresaOptions() { return [{label:'Todas',value:0}, ...this.empresas().map(e => ({label:e.razon_social,value:e.id_empresa}))]; }
  trabajadorOptions() { return [{label:'Seleccionar',value:0}, ...this.trabajadores().map(t => ({label:`${t.nombres} ${t.apellidos}`,value:t.id_trabajador}))]; }
  async ngOnInit(): Promise<void> {
    try { this.empresas.set(await this.admin.catalogoEmpresas()); } catch (e) { this.searchError.set(apiErrorMessage(e)); }
    await this.load();
  }
  async buscar(): Promise<void> {
    if (this.searching() || this.loading()) return;
    this.searching.set(true); this.searchError.set(''); this.trabajador = 0; this.trabajadores.set([]);
    try { const r = await this.admin.trabajadores({ page: 1, size: 20, busqueda: this.busqueda.trim() || undefined }); this.trabajadores.set(r.items); }
    catch (e) { this.searchError.set(apiErrorMessage(e)); } finally { this.searching.set(false); }
  }
  async load(): Promise<void> {
    if (this.loading() || this.searching()) return;
    this.error.set(''); this.imc.set(null); this.salto.set(null); this.seguimiento.set(null);
    let fechas: ReturnType<typeof intervalo>;
    try { fechas = intervalo(this.desde, this.hasta); } catch (e) { this.error.set(e instanceof Error ? e.message : 'Período inválido.'); return; }
    if (this.tipo === 'seguimiento' && !this.trabajador) { this.error.set('Busca y selecciona un trabajador.'); return; }
    this.loading.set(true);
    const f: FiltrosAnalitica = { ...fechas, id_empresa: this.empresa || undefined, modo: this.modo, periodo: this.periodo };
    try {
      if (this.tipo === 'imc') this.imc.set(await this.api.imc(f));
      else if (this.tipo === 'salto-vertical') this.salto.set(await this.api.salto(f));
      else this.seguimiento.set(await this.api.seguimiento(this.trabajador, fechas));
    } catch (e) { this.error.set(apiErrorMessage(e)); } finally { this.loading.set(false); }
  }
}
