import { DialogModule } from 'primeng/dialog';
import { SelectModule } from 'primeng/select';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { UiConfirmationService } from '../../core/services/ui-confirmation.service';
import { ButtonModule } from 'primeng/button';
import { InputTextModule } from 'primeng/inputtext';
import { TagModule } from 'primeng/tag';
import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { AdministracionService } from '../../core/services/administracion.service';
import { Empresa, EmpresaDatos, FiltroEmpresa } from '../../core/models/administracion.models';
import { Paginated } from '../../core/models/api.models';
import { apiErrorMessage } from '../../core/services/api-error';
import { boolFilter, optionalText } from '../../core/services/administracion-form';
import { IconComponent } from '../../shared/components/icon/icon.component';


@Component({
  selector: 'app-empresas-page', standalone: true,
  imports: [DialogModule, DataTableComponent, SelectModule, ButtonModule, InputTextModule, TagModule, FormsModule, IconComponent],
  templateUrl: './empresas.page.html', styleUrl: '../../shared/data-table/table-filters.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EmpresasPage {
  readonly auth = inject(AuthService);
  private readonly api = inject(AdministracionService);
  private readonly feedback = inject(UiFeedbackService);
  private readonly confirmation = inject(UiConfirmationService);
  readonly data = signal<Paginated<Empresa> | null>(null);
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly error = signal('');
  readonly formError = signal('');
  
  readonly canEdit = computed(() => this.auth.user()?.rol === 'ADMINISTRADOR');
  readonly isAdmin = computed(() => this.auth.user()?.rol === 'ADMINISTRADOR');
  readonly modal = signal(false);
  readonly selected = signal<Empresa | null>(null);
  form: EmpresaDatos = { ruc: '', razon_social: '', nombre_contacto: '', correo_contacto: '', telefono: '', direccion: '' };
  activeFilter = '';
  search = '';
  readonly stateOptions = [{ label: 'Todos', value: '' }, { label: 'Activos', value: 'true' }, { label: 'Inactivos', value: 'false' }];
  clearFilters(): void { this.search = ''; this.activeFilter = ''; void this.load(); }
  async ngOnInit(): Promise<void> {
    await this.load();
  }
  async load(page = 1): Promise<void> {
    if (this.loading() || this.saving()) return;
    this.loading.set(true);
    this.error.set('');
    this.data.set(null);
    const filters: FiltroEmpresa = { page, size: 10, activo: boolFilter(this.activeFilter), busqueda: this.search.trim() || undefined };
    try {
      const result = await this.api.empresas(filters);
      if (page > 1 && result.total_pages < page) {
        this.loading.set(false);
        await this.load(Math.max(1, result.total_pages));
      } else this.data.set(result);
    } catch (error) { this.error.set(apiErrorMessage(error)); }
    finally { this.loading.set(false); }
  }
  open(row: Empresa | null = null): void {
    if (!this.canEdit() || this.saving()) return;
    this.selected.set(row);
    this.formError.set('');
    
    this.form = row ? { ruc: row.ruc, razon_social: row.razon_social, nombre_contacto: row.nombre_contacto, correo_contacto: row.correo_contacto, telefono: row.telefono, direccion: row.direccion } : { ruc: '', razon_social: '', nombre_contacto: '', correo_contacto: '', telefono: '', direccion: '' };
    
    this.modal.set(true);
  }
  close(): void { if (!this.saving()) { this.modal.set(false);  } }
  async save(): Promise<void> {
    if (!this.canEdit() || this.saving()) return;
    const row = this.selected();
    const datos: EmpresaDatos = { ...this.form };
    datos.ruc = datos.ruc.trim();
    datos.razon_social = datos.razon_social.trim();
    datos.nombre_contacto = optionalText(datos.nombre_contacto);
    datos.correo_contacto = optionalText(datos.correo_contacto);
    datos.telefono = optionalText(datos.telefono);
    datos.direccion = optionalText(datos.direccion);
    if (!/^[0-9]{11}$/.test(datos.ruc) || !datos.razon_social) {
      this.formError.set('Ingresa un RUC de 11 dígitos y la razón social.'); this.feedback.warn('Ingresa un RUC de 11 dígitos y la razón social.'); return;
    }
    this.saving.set(true);
    this.formError.set('');
    try {
      if (row) {
        const { ruc: _ruc, ...cambios } = datos;
        await this.api.editarEmpresa(row.id_empresa, cambios);
      } else await this.api.crearEmpresa(datos);
      this.modal.set(false);
      
      this.feedback.success(row ? 'Registro actualizado.' : 'Registro creado.');
    } catch (error) { const msg = apiErrorMessage(error); this.formError.set(msg); this.feedback.error(msg); return; }
    finally { this.saving.set(false); }
    await this.load(row ? this.data()?.page ?? 1 : 1);
  }
  async changeState(row: Empresa): Promise<void> {
    if (!this.isAdmin() || this.saving()) return;
    if (!await this.confirmation.ask(
      row.activo ? '¿Desactivar empresa?' : '¿Activar empresa?',
      row.activo ? 'El registro quedará inactivo. Se conservará la información existente.' : 'El registro volverá a estar activo.',
      row.activo ? 'Desactivar' : 'Activar', row.activo)) return;
    if (!this.isAdmin() || this.saving()) return;
    const page = this.data()?.page ?? 1;
    this.saving.set(true);
    this.error.set('');
    
    try { await this.api.estadoEmpresa(row.id_empresa, !row.activo); this.feedback.success('Estado actualizado.'); }
    catch (error) { this.error.set(apiErrorMessage(error)); return; }
    finally { this.saving.set(false); }
    await this.load(page);
  }
}
