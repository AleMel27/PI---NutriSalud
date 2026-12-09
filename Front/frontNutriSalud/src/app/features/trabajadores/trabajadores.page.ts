import { HttpErrorResponse } from '@angular/common/http';
import { DatePickerModule } from 'primeng/datepicker';
import { DialogModule } from 'primeng/dialog';
import { CivilDatePipe, civilString } from '../../shared/forms/civil-form';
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
import { FormsModule, NgModel } from '@angular/forms';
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
  imports: [CivilDatePipe, DialogModule, DatePickerModule, SelectModule, InputTextModule, ButtonModule, RouterLink, EstadoAutorizacionPipe, FechaLimaPipe, FormsModule, IconComponent, AvatarComponent, AccionesClinicasComponent],
  templateUrl: './trabajadores.page.html', styleUrl: '../../shared/data-table/table-filters.css',
  styles: `
    .field-label { position: relative; }
    .ns-prime-field.invalid { border-color: var(--red); background: #fffafa; }
    .field-error { margin: 0; color: var(--red); font-size: 11px; font-weight: 550; line-height: 1.3; }
  `,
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
  readonly nombresInvalidAttempt = signal(false);
  readonly correoDuplicado = signal(false);
  readonly apellidosInvalidAttempt = signal(false);
  readonly apellidosPattern = '^(?=.*[A-Za-zÁÉÍÓÚáéíóúÜüÑñ])[A-Za-zÁÉÍÓÚáéíóúÜüÑñ ]+$';
  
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
    const search = this.search.trim();
    const tokens = this.searchTokens(search);
    const filters: FiltroTrabajador = { page, size: 10, activo: boolFilter(this.activeFilter), busqueda: search || undefined, id_empresa: this.companyFilter || undefined, correo_verificado: boolFilter(this.verifiedFilter) };
    try {
      if (tokens.length > 1) {
        const result = await this.searchByFullName(page, tokens);
        this.data.set(result);
        await this.refreshAutorizaciones();
      } else {
        const result = await this.api.trabajadores(filters);
        if (page > 1 && result.total_pages < page) {
          this.loading.set(false);
          await this.load(Math.max(1, result.total_pages));
        } else { this.data.set(result); await this.refreshAutorizaciones(); }
      }
    } catch (error) { this.error.set(apiErrorMessage(error)); }
    finally { this.loading.set(false); }
  }
  open(row: Trabajador | null = null): void {
    if (!this.canEdit() || this.saving()) return;
    this.selected.set(row);
    this.formError.set('');
    this.nombresInvalidAttempt.set(false);
    this.correoDuplicado.set(false);
    this.apellidosInvalidAttempt.set(false);
    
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
    if (!this.isDocumentoValido(datos.tipo_documento, datos.numero_documento)) {
      const msg = this.documentoErrorMessage(datos.tipo_documento);
      this.formError.set(msg); this.feedback.warn(msg); return;
    }
    if (!this.isApellidosValidos(datos.nombres)) {
      const msg = 'Los nombres solo pueden contener letras';
      this.formError.set(msg); this.feedback.warn(msg); return;
    }
    if (!this.isApellidosValidos(datos.apellidos)) {
      const msg = 'Los apellidos solo pueden contener letras';
      this.formError.set(msg); this.feedback.warn(msg); return;
    }
    if (!this.isTelefonoValido(datos.telefono)) {
      const msg = 'El teléfono debe tener 9 dígitos';
      this.formError.set(msg); this.feedback.warn(msg); return;
    }
    this.saving.set(true);
    this.formError.set('');
    try {
      if (row) {
        const { id_empresa: _empresa, tipo_documento: _tipo, numero_documento: _documento, ...cambios } = datos;
        await this.api.editarTrabajador(row.id_trabajador, cambios);
      } else await this.api.crearTrabajador(datos);
      this.modal.set(false);
      
      this.feedback.success(row ? 'Registro actualizado.' : 'Registro creado.');
    } catch (error) {
      const duplicate = error instanceof HttpErrorResponse && error.status === 409 && error.error?.code === 'CORREO_DUPLICADO';
      this.correoDuplicado.set(duplicate);
      const msg = duplicate ? 'El correo electrónico ya está registrado para otro trabajador.' : apiErrorMessage(error);
      this.formError.set(msg); this.feedback.error(msg); return;
    }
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

  readonly civilString = civilString;
  readonly editorCompanyOptions = computed(() => this.companies().map(c => ({label: c.razon_social, value: c.id_empresa, disabled: !c.activo})));
  readonly documentOptions = [{label:'DNI',value:'DNI'}, {label:'CE',value:'CE'}, {label:'Pasaporte',value:'PASAPORTE'}];
  readonly sexOptions = [{label:'Masculino',value:'M'}, {label:'Femenino',value:'F'}];
  documentMaxLength(tipo: TrabajadorDatos['tipo_documento'] = this.form.tipo_documento): number {
    return tipo === 'DNI' ? 8 : 9;
  }

  documentoPattern(tipo: TrabajadorDatos['tipo_documento'] = this.form.tipo_documento): string {
    if (tipo === 'DNI') return '^[0-9]{8}$';
    if (tipo === 'CE') return '^[0-9]{1,9}$';
    return '^[A-Za-z0-9]{1,9}$';
  }

  private sanitizeDocumento(value: string, tipo: TrabajadorDatos['tipo_documento'] = this.form.tipo_documento): string {
    const cleaned = tipo === 'PASAPORTE'
      ? value.replace(/[^A-Za-z0-9]/g, '')
      : value.replace(/[^0-9]/g, '');
    return cleaned.slice(0, this.documentMaxLength(tipo));
  }

  onTipoDocumentoChange(tipo: TrabajadorDatos['tipo_documento'], docModel: NgModel): void {
    this.form.tipo_documento = tipo;
    const sanitized = this.sanitizeDocumento(this.form.numero_documento ?? '', tipo);
    this.form.numero_documento = sanitized;
    docModel.control.setValue(sanitized);
    if (sanitized) docModel.control.markAsTouched();
    queueMicrotask(() => docModel.control.updateValueAndValidity());
  }

  onDocumentoInput(event: Event, docModel: NgModel): void {
    const input = event.target as HTMLInputElement;
    const sanitized = this.sanitizeDocumento(input.value);
    if (input.value !== sanitized) input.value = sanitized;
    this.form.numero_documento = sanitized;
    docModel.control.setValue(sanitized);
  }

  onNombreInput(event: Event, model: NgModel): void {
    const input = event.target as HTMLInputElement;
    const raw = input.value;
    const sanitized = raw.replace(/[^A-Za-zÁÉÍÓÚáéíóúÜüÑñ ]/g, '');
    this.nombresInvalidAttempt.set(raw !== sanitized);
    if (input.value !== sanitized) input.value = sanitized;
    this.form.nombres = sanitized;
    model.control.setValue(sanitized);
  }
  nombreError(model: NgModel): string {
    if (this.nombresInvalidAttempt()) return 'Los nombres solo pueden contener letras';
    if (!(model.invalid && (model.touched || model.dirty))) return '';
    return model.hasError('required') ? 'El nombre es obligatorio.' : 'Los nombres solo pueden contener letras';
  }
  onApellidosInput(event: Event, apellidosModel: NgModel): void {
    const input = event.target as HTMLInputElement;
    const raw = input.value;
    const sanitized = raw.replace(/[^A-Za-zÁÉÍÓÚáéíóúÜüÑñ ]/g, '');
    this.apellidosInvalidAttempt.set(raw !== sanitized);
    if (input.value !== sanitized) input.value = sanitized;
    this.form.apellidos = sanitized;
    apellidosModel.control.setValue(sanitized);
  }

  isDocumentoValido(
    tipo: TrabajadorDatos['tipo_documento'] = this.form.tipo_documento,
    valor: string = this.form.numero_documento,
  ): boolean {
    const doc = (valor ?? '').trim();
    return new RegExp(this.documentoPattern(tipo)).test(doc);
  }

  isApellidosValidos(valor: string = this.form.apellidos): boolean {
    const apellidos = (valor ?? '').trim();
    return apellidos.length > 0 && new RegExp(this.apellidosPattern).test(apellidos);
  }

  documentoErrorMessage(tipo: TrabajadorDatos['tipo_documento'] = this.form.tipo_documento): string {
    if (tipo === 'DNI') return 'El DNI debe tener 8 dígitos';
    if (tipo === 'CE') return 'El CE debe tener máximo 9 dígitos';
    return 'El pasaporte debe tener máximo 9 caracteres alfanuméricos';
  }

  documentoError(docModel: NgModel): string {
    if (!(docModel.invalid && (docModel.touched || docModel.dirty))) return '';
    if (docModel.hasError('required')) return 'El número de documento es obligatorio.';
    return this.documentoErrorMessage();
  }

  apellidosError(apellidosModel: NgModel): string {
    if (this.apellidosInvalidAttempt()) return 'Los apellidos solo pueden contener letras';
    if (!(apellidosModel.invalid && (apellidosModel.touched || apellidosModel.dirty))) return '';
    if (apellidosModel.hasError('required')) return 'Los apellidos son obligatorios.';
    return 'Los apellidos solo pueden contener letras';
  }

  isFormValid(): boolean {
    return (
      this.form.id_empresa > 0 &&
      this.isApellidosValidos(this.form.nombres) &&
      !this.correoDuplicado() &&
      this.form.correo.trim().length > 0 &&
      !!this.form.fecha_nacimiento &&
      this.isDocumentoValido() &&
      this.isApellidosValidos() &&
      this.isTelefonoValido()
    );
  }

  onTelefonoInput(event: Event, telefonoModel: NgModel): void {
    const input = event.target as HTMLInputElement;
    const sanitized = input.value.replace(/[^0-9]/g, '').slice(0, 9);
    if (input.value !== sanitized) input.value = sanitized;
    this.form.telefono = sanitized;
    telefonoModel.control.setValue(sanitized);
  }

  isTelefonoValido(valor: string | null = this.form.telefono): boolean {
    const tel = (valor ?? '').trim();
    return tel === '' || /^[0-9]{9}$/.test(tel);
  }

  telefonoError(telefonoModel: NgModel): string {
    if (!(telefonoModel.invalid && (telefonoModel.touched || telefonoModel.dirty))) return '';
    return 'El teléfono debe tener 9 dígitos';
  }

  private normalizeSearchText(value: string): string {
    return value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  }

  private searchTokens(search: string): string[] {
    return this.normalizeSearchText(search).split(/\s+/).filter(Boolean);
  }

  private async searchByFullName(page: number, tokens: string[]): Promise<Paginated<Trabajador>> {
    const anchor = [...tokens].sort((a, b) => b.length - a.length)[0];
    const allMatches: Trabajador[] = [];
    for (let current = 1; ; current++) {
      const batch = await this.api.trabajadores({
        page: current,
        size: 100,
        activo: boolFilter(this.activeFilter),
        busqueda: anchor,
        id_empresa: this.companyFilter || undefined,
        correo_verificado: boolFilter(this.verifiedFilter),
      });
      for (const worker of batch.items) {
        const haystack = this.normalizeSearchText(`${worker.nombres} ${worker.apellidos} ${worker.numero_documento}`);
        if (tokens.every((token) => haystack.includes(token))) {
          allMatches.push(worker);
        }
      }
      if (current >= batch.total_pages || !batch.items.length) break;
    }
    const pageSize = 10;
    const total = allMatches.length;
    const totalPages = Math.ceil(total / pageSize);
    const safePage = totalPages > 0 ? Math.min(Math.max(1, page), totalPages) : 1;
    const start = (safePage - 1) * pageSize;
    return {
      items: allMatches.slice(start, start + pageSize),
      page: safePage,
      size: pageSize,
      total,
      total_pages: totalPages,
    };
  }
}
