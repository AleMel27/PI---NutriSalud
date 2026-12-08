import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { UiConfirmationService } from '../../core/services/ui-confirmation.service';
import { ClinicaService } from '../../core/services/clinica.service';
import { EstadoMedico } from '../../core/models/clinica.models';
import { AccionesClinicasComponent } from './acciones-clinicas.component';
import { RouterLink } from '@angular/router';
import { SelectModule } from 'primeng/select';
import { InputTextModule } from 'primeng/inputtext';
import { ButtonModule } from 'primeng/button';
import { FormsModule } from '@angular/forms';
import { EstadoAutorizacionPipe } from '../../shared/pipes/estado-autorizacion.pipe';
import { FechaLimaPipe } from '../../shared/pipes/fecha-lima.pipe';
import { AuthService } from '../../core/services/auth.service';
import { AdministracionService } from '../../core/services/administracion.service';
import { Trabajador, TrabajadorDatos, FiltroTrabajador, Empresa } from '../../core/models/administracion.models';
import { Paginated } from '../../core/models/api.models';
import { apiErrorMessage } from '../../core/services/api-error';
import { boolFilter, optionalText, peruToday } from '../../core/services/administracion-form';
import { IconComponent } from '../../shared/components/icon/icon.component';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';

@Component({
  selector: 'app-trabajadores-page', standalone: true,
  imports: [SelectModule, InputTextModule, ButtonModule, RouterLink, EstadoAutorizacionPipe, FechaLimaPipe, FormsModule, IconComponent, AvatarComponent, AccionesClinicasComponent],
  templateUrl: './trabajadores.page.html', styleUrl: '../../shared/data-table/table-filters.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TrabajadoresPage {
  readonly auth = inject(AuthService);
  private readonly api = inject(AdministracionService);
  private readonly feedback = inject(UiFeedbackService);
  private readonly confirmation = inject(UiConfirmationService);
  readonly data = signal<Paginated<Trabajador> | null>(null);
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly error = signal('');
  readonly formError = signal('');
  
  readonly canEdit = computed(() => this.auth.user()?.rol === 'ADMINISTRADOR' || this.auth.user()?.rol === 'EVALUADOR');
  readonly isAdmin = computed(() => this.auth.user()?.rol === 'ADMINISTRADOR');
  private readonly clinicaApi = inject(ClinicaService);
  readonly autorizaciones = signal<Record<number, EstadoMedico | null>>({});
  readonly isMedico = computed(() => this.auth.user()?.rol === 'MEDICO_OCUPACIONAL');
  private estadoVersion = 0;
  private estadoTimer?: ReturnType<typeof setInterval>;
  private destroyed = false;
  async refreshAutorizaciones(): Promise<void> {
    const rows = this.data()?.items ?? [];
    const version = ++this.estadoVersion;
    const entries = await Promise.all(rows.map(async row => {
      try { return [row.id_trabajador, await this.clinicaApi.estado(row.id_trabajador)] as const; }
      catch { return [row.id_trabajador, null] as const; }
    }));
    if (!this.destroyed && version === this.estadoVersion) this.autorizaciones.set(Object.fromEntries(entries));
  }
  ngOnDestroy(): void {
    this.destroyed = true;
    if (this.estadoTimer) clearInterval(this.estadoTimer);
  }
  readonly clinical = signal<{ row: Trabajador; mode: 'otp' | 'autorizacion' } | null>(null);
  async closeClinical(verified: boolean): Promise<void> {
    const mode = this.clinical()?.mode;
    this.clinical.set(null);
    if (mode === 'autorizacion') { await this.refreshAutorizaciones(); return; }
    if (verified) { this.feedback.success('Correo verificado.'); await this.load(this.data()?.page ?? 1); }
  }
  readonly modal = signal(false);
  readonly selected = signal<Trabajador | null>(null);
  form: TrabajadorDatos = { id_empresa: 0, tipo_documento: 'DNI', numero_documento: '', nombres: '', apellidos: '', fecha_nacimiento: '', sexo: 'M', correo: '', telefono: '', cargo: '', area: '' };
  activeFilter = '';
  search = '';
  readonly companies = signal<Empresa[]>([]);
  readonly today = peruToday();
  companyFilter = 0;
  verifiedFilter = '';
  readonly companyOptions = computed(() => [{ label: 'Todas', value: 0 }, ...this.companies().map(c => ({ label: c.razon_social, value: c.id_empresa }))]);
  readonly mailOptions = [{ label: 'Todos', value: '' }, { label: 'Verificado', value: 'true' }, { label: 'Sin verificar', value: 'false' }];
  readonly stateOptions = [{ label: 'Todos', value: '' }, { label: 'Activos', value: 'true' }, { label: 'Inactivos', value: 'false' }];
  clearFilters(): void { this.search = ''; this.companyFilter = 0; this.verifiedFilter = ''; this.activeFilter = ''; void this.load(); }
  async ngOnInit(): Promise<void> {
    await this.load();
    if (this.destroyed) return;
    this.estadoTimer = setInterval(() => {
      if (!this.loading() && !this.saving() && !this.clinical()) void this.refreshAutorizaciones();
    }, 60_000);
    try { this.companies.set(await this.api.catalogoEmpresas()); }
    catch (error) { this.error.set(apiErrorMessage(error)); }
  }
  companyName(id: number): string { return this.companies().find(c => c.id_empresa === id)?.razon_social ?? `Empresa ${id}`; }
  initials(row: Trabajador): string { return `${row.nombres[0] ?? ''}${row.apellidos[0] ?? ''}`.toUpperCase(); }
  async load(page = 1): Promise<void> {
    if (this.loading() || this.saving()) return;
    this.loading.set(true);
    this.error.set('');
    this.estadoVersion++;
    this.autorizaciones.set({});
    this.data.set(null);
    const filters: FiltroTrabajador = { page, size: 10, activo: boolFilter(this.activeFilter), busqueda: this.search.trim() || undefined, id_empresa: this.companyFilter || undefined, correo_verificado: boolFilter(this.verifiedFilter) };
    try {
      const result = await this.api.trabajadores(filters);
      if (page > 1 && result.total_pages < page) {
        this.loading.set(false);
        await this.load(Math.max(1, result.total_pages));
      } else { this.data.set(result); await this.refreshAutorizaciones(); }
    } catch (error) { this.error.set(apiErrorMessage(error)); }
    finally { this.loading.set(false); }
  }
  open(row: Trabajador | null = null): void {
    if (!this.canEdit() || this.saving()) return;
    this.selected.set(row);
    this.formError.set('');
    
    this.form = row ? { id_empresa: row.id_empresa, tipo_documento: row.tipo_documento, numero_documento: row.numero_documento, nombres: row.nombres, apellidos: row.apellidos, fecha_nacimiento: row.fecha_nacimiento, sexo: row.sexo, correo: row.correo, telefono: row.telefono, cargo: row.cargo, area: row.area } : { id_empresa: 0, tipo_documento: 'DNI', numero_documento: '', nombres: '', apellidos: '', fecha_nacimiento: '', sexo: 'M', correo: '', telefono: '', cargo: '', area: '' };
    
    this.modal.set(true);
  }
  close(): void { if (!this.saving()) { this.modal.set(false);  } }
  async save(): Promise<void> {
    if (!this.canEdit() || this.saving()) return;
    const row = this.selected();
    const datos: TrabajadorDatos = { ...this.form };
    datos.numero_documento = datos.numero_documento.trim();
    datos.nombres = datos.nombres.trim();
    datos.apellidos = datos.apellidos.trim();
    datos.correo = datos.correo.trim();
    datos.telefono = optionalText(datos.telefono);
    datos.cargo = optionalText(datos.cargo);
    datos.area = optionalText(datos.area);
    if (!datos.id_empresa || !datos.nombres || !datos.apellidos || !datos.correo || !datos.fecha_nacimiento || !datos.numero_documento ||
        (datos.tipo_documento === 'DNI' && !/^[0-9]{8}$/.test(datos.numero_documento))) {
      this.formError.set('Completa los campos requeridos; el DNI debe tener 8 dígitos.'); this.feedback.warn('Completa los campos requeridos; el DNI debe tener 8 dígitos.'); return;
    }
    this.saving.set(true);
    this.formError.set('');
    try {
      if (row) {
        const { id_empresa: _empresa, ...cambios } = datos;
        await this.api.editarTrabajador(row.id_trabajador, cambios);
      } else await this.api.crearTrabajador(datos);
      this.modal.set(false);
      
      this.feedback.success(row ? 'Registro actualizado.' : 'Registro creado.');
    } catch (error) { const msg = apiErrorMessage(error); this.formError.set(msg); this.feedback.error(msg); return; }
    finally { this.saving.set(false); }
    await this.load(row ? this.data()?.page ?? 1 : 1);
  }
  async changeState(row: Trabajador): Promise<void> {
    if (!this.isAdmin() || this.saving()) return;
    if (!await this.confirmation.ask(
      row.activo ? '¿Desactivar trabajador?' : '¿Activar trabajador?',
      row.activo ? 'El registro quedará inactivo. Se conservará la información existente.' : 'El registro volverá a estar activo.',
      row.activo ? 'Desactivar' : 'Activar', row.activo)) return;
    if (!this.isAdmin() || this.saving()) return;
    const page = this.data()?.page ?? 1;
    this.saving.set(true);
    this.error.set('');
    
    try { await this.api.estadoTrabajador(row.id_trabajador, !row.activo); this.feedback.success('Estado actualizado.'); }
    catch (error) { this.error.set(apiErrorMessage(error)); return; }
    finally { this.saving.set(false); }
    await this.load(page);
  }
}
