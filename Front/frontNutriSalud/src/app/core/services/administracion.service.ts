import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom, map } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ApiResponse, Paginated } from '../models/api.models';
import { Rol, Usuario, UsuarioDatos, UsuarioRegistro, Empresa, EmpresaDatos, Trabajador, TrabajadorDatos,
  FiltroUsuario, FiltroEmpresa, FiltroTrabajador } from '../models/administracion.models';

@Injectable({ providedIn: 'root' })
export class AdministracionService {
  private readonly http = inject(HttpClient);
  private readonly api = environment.apiUrl;

  private get<T>(path: string, filtros: object = {}) {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(filtros)) {
      if (value !== undefined && value !== null && value !== '') params = params.set(key, String(value));
    }
    return firstValueFrom(this.http.get<ApiResponse<T>>(`${this.api}${path}`, { params }).pipe(map(r => r.data)));
  }
  private write<T>(method: 'POST' | 'PATCH', path: string, body: object | null) {
    return firstValueFrom(this.http.request<ApiResponse<T>>(method, `${this.api}${path}`, { body }).pipe(map(r => r.data)));
  }
  roles() { return this.get<Rol[]>('/roles'); }
  rol(id: number) { return this.get<Rol>(`/roles/${id}`); }
  usuarios(filtros: FiltroUsuario) { return this.get<Paginated<Usuario>>('/usuarios', filtros); }
  usuario(id: number) { return this.get<Usuario>(`/usuarios/${id}`); }
  crearUsuario(datos: UsuarioRegistro) { return this.write<Usuario>('POST', '/usuarios', datos); }
  editarUsuario(id: number, datos: Partial<UsuarioDatos>) { return this.write<Usuario>('PATCH', `/usuarios/${id}`, datos); }
  estadoUsuario(id: number, activo: boolean) {
    return this.write<Usuario>('PATCH', `/usuarios/${id}/${activo ? 'activar' : 'desactivar'}`, null);
  }
  empresas(filtros: FiltroEmpresa) { return this.get<Paginated<Empresa>>('/empresas', filtros); }
  empresa(id: number) { return this.get<Empresa>(`/empresas/${id}`); }
  crearEmpresa(datos: EmpresaDatos) { return this.write<Empresa>('POST', '/empresas', datos); }
  editarEmpresa(id: number, datos: Partial<EmpresaDatos>) { return this.write<Empresa>('PATCH', `/empresas/${id}`, datos); }
  estadoEmpresa(id: number, activo: boolean) {
    return this.write<Empresa>('PATCH', `/empresas/${id}/${activo ? 'activar' : 'desactivar'}`, null);
  }
  trabajadores(filtros: FiltroTrabajador) { return this.get<Paginated<Trabajador>>('/trabajadores', filtros); }
  trabajador(id: number) { return this.get<Trabajador>(`/trabajadores/${id}`); }
  crearTrabajador(datos: TrabajadorDatos) { return this.write<Trabajador>('POST', '/trabajadores', datos); }
  editarTrabajador(id: number, datos: Partial<TrabajadorDatos>) { return this.write<Trabajador>('PATCH', `/trabajadores/${id}`, datos); }
  estadoTrabajador(id: number, activo: boolean) {
    return this.write<Trabajador>('PATCH', `/trabajadores/${id}/${activo ? 'activar' : 'desactivar'}`, null);
  }
  empresaPorRuc(ruc: string) { return this.get<Empresa>(`/empresas/por-ruc/${encodeURIComponent(ruc)}`); }
  trabajadorPorDocumento(tipo_documento: TrabajadorDatos['tipo_documento'], numero_documento: string) {
    return this.get<Trabajador>('/trabajadores/por-documento', { tipo_documento, numero_documento });
  }
  async catalogoEmpresas(): Promise<Empresa[]> {
    const items: Empresa[] = [];
    for (let page = 1; ; page++) {
      const result = await this.empresas({ page, size: 100 });
      items.push(...result.items);
      if (page >= result.total_pages || !result.items.length) return items;
    }
  }
}
