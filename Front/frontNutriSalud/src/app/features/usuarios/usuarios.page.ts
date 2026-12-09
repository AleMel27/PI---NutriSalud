import { PasswordModule } from 'primeng/password';
import { DialogModule } from 'primeng/dialog';
import { InputTextModule } from 'primeng/inputtext';
import { SelectModule } from 'primeng/select';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { UiConfirmationService } from '../../core/services/ui-confirmation.service';
import { ButtonModule } from 'primeng/button';
import { TagModule } from 'primeng/tag';
import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule, NgModel } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { AdministracionService } from '../../core/services/administracion.service';
import { Usuario, UsuarioDatos, FiltroUsuario, Rol } from '../../core/models/administracion.models';
import { Paginated, ROLE_LABELS } from '../../core/models/api.models';
import { apiErrorMessage } from '../../core/services/api-error';
import { boolFilter } from '../../core/services/administracion-form';
import { IconComponent } from '../../shared/components/icon/icon.component';


@Component({
  selector: 'app-usuarios-page', standalone: true,
  imports: [InputTextModule, DialogModule, PasswordModule, DataTableComponent, SelectModule, ButtonModule, TagModule, FormsModule, IconComponent],
  templateUrl: './usuarios.page.html', styleUrl: '../../shared/data-table/table-filters.css',
  styles: `
    .field-label { position: relative; }
    .ns-prime-field.invalid { border-color: var(--red); background: #fffafa; }
    .field-error { margin: 0; color: var(--red); font-size: 11px; font-weight: 550; line-height: 1.3; }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class UsuariosPage {
  readonly auth = inject(AuthService);
  private readonly api = inject(AdministracionService);
  private readonly feedback = inject(UiFeedbackService);
  private readonly confirmation = inject(UiConfirmationService);
  readonly data = signal<Paginated<Usuario> | null>(null);
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly error = signal('');
  readonly formError = signal('');
  readonly nombresInvalidAttempt = signal(false);
  readonly apellidosInvalidAttempt = signal(false);
  readonly soloLetrasPattern = '^(?=.*[A-Za-zÁÉÍÓÚáéíóúÜüÑñ])[A-Za-zÁÉÍÓÚáéíóúÜüÑñ ]+$';
  
  readonly canEdit = computed(() => this.auth.user()?.rol === 'ADMINISTRADOR');
  readonly isAdmin = computed(() => this.auth.user()?.rol === 'ADMINISTRADOR');
  readonly modal = signal(false);
  readonly selected = signal<Usuario | null>(null);
  form: UsuarioDatos = { nombres: '', apellidos: '', nombre_usuario: '', correo: '', id_rol: 0 };
  activeFilter = '';
  readonly roles = signal<Rol[]>([]);
  readonly roleLabels = ROLE_LABELS;
  roleFilter = 0;
  password = '';
  readonly stateOptions = [{ label: 'Todos', value: '' }, { label: 'Activos', value: 'true' }, { label: 'Inactivos', value: 'false' }];
  readonly roleOptions = computed(() => [{ label: 'Todos', value: 0 }, ...this.roles().map(role => ({ label: this.roleLabels[role.nombre], value: role.id_rol }))]);
  readonly editorRoleOptions = computed(() => this.roles().map(role => ({label: this.roleLabels[role.nombre], value: role.id_rol})));
  clearFilters(): void { this.roleFilter = 0; this.activeFilter = ''; void this.load(); }
  async ngOnInit(): Promise<void> {
    await this.load();
    try { this.roles.set(await this.api.roles()); }
    catch (error) { this.error.set(apiErrorMessage(error)); }
  }
  roleName(id: number): string { const role = this.roles().find(r => r.id_rol === id); return role ? this.roleLabels[role.nombre] : `Rol ${id}`; }
  async load(page = 1): Promise<void> {
    if (this.loading() || this.saving()) return;
    this.loading.set(true);
    this.error.set('');
    this.data.set(null);
    const filters: FiltroUsuario = { page, size: 10, activo: boolFilter(this.activeFilter), id_rol: this.roleFilter || undefined };
    try {
      const result = await this.api.usuarios(filters);
      if (page > 1 && result.total_pages < page) {
        this.loading.set(false);
        await this.load(Math.max(1, result.total_pages));
      } else this.data.set(result);
    } catch (error) { this.error.set(apiErrorMessage(error)); }
    finally { this.loading.set(false); }
  }
  open(row: Usuario | null = null): void {
    if (!this.canEdit() || this.saving()) return;
    this.selected.set(row);
    this.formError.set('');
    this.nombresInvalidAttempt.set(false);
    this.apellidosInvalidAttempt.set(false);
    
    this.form = row ? { nombres: row.nombres, apellidos: row.apellidos, nombre_usuario: row.nombre_usuario, correo: row.correo, id_rol: row.id_rol } : { nombres: '', apellidos: '', nombre_usuario: '', correo: '', id_rol: 0 };
    this.password = "";
    this.modal.set(true);
  }
  close(): void { if (!this.saving()) { this.modal.set(false); this.password = ""; } }
  async save(): Promise<void> {
    if (!this.canEdit() || this.saving()) return;
    const row = this.selected();
    const datos: UsuarioDatos = { ...this.form };
    datos.nombres = datos.nombres.trim();
    datos.apellidos = datos.apellidos.trim();
    datos.nombre_usuario = datos.nombre_usuario.trim();
    datos.correo = datos.correo.trim();
    if (!datos.id_rol || !datos.nombres || !datos.apellidos || !datos.nombre_usuario || !datos.correo) {
      this.formError.set('Completa los campos obligatorios.'); this.feedback.warn('Completa los campos obligatorios.'); return;
    }
    if (!this.isSoloLetrasValido(datos.nombres) || !this.isSoloLetrasValido(datos.apellidos)) {
      const msg = 'Solo se permiten letras';
      this.formError.set(msg); this.feedback.warn(msg); return;
    }
    if (!row && (this.password.length < 6 || new TextEncoder().encode(this.password).length > 72)) {
      this.formError.set('La contraseña debe tener al menos 6 caracteres y hasta 72 bytes.'); this.feedback.warn('La contraseña debe tener al menos 6 caracteres y hasta 72 bytes.'); return;
    }
    this.saving.set(true);
    this.formError.set('');
    try {
      if (row) {
        if (row.id_usuario === this.auth.user()?.id_usuario) {
          const { id_rol: _rol, ...cambios } = datos;
          await this.api.editarUsuario(row.id_usuario, cambios);
          await this.auth.restore();
        } else await this.api.editarUsuario(row.id_usuario, datos);
      } else await this.api.crearUsuario({ ...datos, password: this.password });
      this.modal.set(false);
      this.password = "";
      this.feedback.success(row ? 'Registro actualizado.' : 'Registro creado.');
    } catch (error) { const msg = apiErrorMessage(error); this.formError.set(msg); this.feedback.error(msg); return; }
    finally { this.saving.set(false); }
    await this.load(row ? this.data()?.page ?? 1 : 1);
  }
  async changeState(row: Usuario): Promise<void> {
    if (!this.isAdmin() || this.saving() || row.id_usuario === this.auth.user()?.id_usuario) return;
    if (!await this.confirmation.ask(
      row.activo ? '¿Desactivar usuario?' : '¿Activar usuario?',
      row.activo ? 'El registro quedará inactivo. Se conservará la información existente.' : 'El registro volverá a estar activo.',
      row.activo ? 'Desactivar' : 'Activar', row.activo)) return;
    if (!this.isAdmin() || this.saving()) return;
    if (row.id_usuario === this.auth.user()?.id_usuario) return;
    const page = this.data()?.page ?? 1;
    this.saving.set(true);
    this.error.set('');
    
    try { await this.api.estadoUsuario(row.id_usuario, !row.activo); this.feedback.success('Estado actualizado.'); }
    catch (error) { this.error.set(apiErrorMessage(error)); return; }
    finally { this.saving.set(false); }
    await this.load(page);
  }

  onNombreInput(field: 'nombres' | 'apellidos', event: Event, model: NgModel): void {
    const input = event.target as HTMLInputElement;
    const raw = input.value;
    const sanitized = raw.replace(/[^A-Za-zÁÉÍÓÚáéíóúÜüÑñ ]/g, '');
    const attemptSignal = field === 'nombres' ? this.nombresInvalidAttempt : this.apellidosInvalidAttempt;
    attemptSignal.set(raw !== sanitized);
    if (input.value !== sanitized) input.value = sanitized;
    this.form[field] = sanitized;
    model.control.setValue(sanitized);
  }

  isSoloLetrasValido(valor: string): boolean {
    const text = (valor ?? '').trim();
    return text.length > 0 && new RegExp(this.soloLetrasPattern).test(text);
  }

  nombreError(field: 'nombres' | 'apellidos', model: NgModel): string {
    const attemptSignal = field === 'nombres' ? this.nombresInvalidAttempt : this.apellidosInvalidAttempt;
    if (attemptSignal()) return 'Solo se permiten letras';
    if (!(model.invalid && (model.touched || model.dirty))) return '';
    if (model.hasError('required')) return field === 'nombres' ? 'El nombre es obligatorio.' : 'Los apellidos son obligatorios.';
    return 'Solo se permiten letras';
  }

  isFormValid(): boolean {
    return (
      this.form.id_rol > 0 &&
      this.isSoloLetrasValido(this.form.nombres) &&
      this.isSoloLetrasValido(this.form.apellidos) &&
      this.form.nombre_usuario.trim().length > 0 &&
      this.form.correo.trim().length > 0 &&
      (!!this.selected() || this.password.length >= 6)
    );
  }
}
