import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom, map } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ApiResponse, Paginated } from '../models/api.models';
import { SolicitudOtp, Verificacion, DecisionDatos, Decision, EstadoMedico, Evaluacion, ImcDatos, ImcDetalle, SaltoDatos, SaltoDetalle, Correccion, FiltroEvaluacion, TipoEvaluacion, Clasificacion } from '../models/clinica.models';

@Injectable({ providedIn: 'root' })
export class ClinicaService {
  private readonly http = inject(HttpClient);
  private readonly base = environment.apiUrl;
  private get<T>(path: string, filters: object = {}) {
    let params = new HttpParams();
    for (const [key, value] of Object.entries(filters)) {
      if (value !== undefined && value !== null && value !== '') params = params.set(key, String(value));
    }
    return firstValueFrom(this.http.get<ApiResponse<T>>(this.base + path, { params }).pipe(map(r => r.data)));
  }
  private write<T>(method: 'POST' | 'PATCH', path: string, body: object) {
    return firstValueFrom(this.http.request<ApiResponse<T>>(method, this.base + path, { body }).pipe(map(r => r.data)));
  }
  solicitar(datos: SolicitudOtp) { return this.write<Verificacion>('POST', '/verificaciones-correo/solicitar', datos); }
  reenviar(datos: SolicitudOtp) { return this.write<Verificacion>('POST', '/verificaciones-correo/reenviar', datos); }
  confirmar(datos: SolicitudOtp & { codigo: string }) { return this.write<Verificacion>('POST', '/verificaciones-correo/confirmar', datos); }
  autorizar(datos: DecisionDatos) { return this.write<Decision>('POST', '/autorizaciones-salto-vertical', datos); }
  estado(id: number) { return this.get<EstadoMedico>(`/autorizaciones-salto-vertical/trabajador/${id}/estado`); }
  decisiones(id: number, page = 1) { return this.get<{ id_trabajador: number; autorizaciones: Decision[] }>(`/autorizaciones-salto-vertical/trabajador/${id}/historial`, { page, size: 10 }); }
  evaluaciones(filtros: FiltroEvaluacion) { return this.get<Paginated<Evaluacion>>('/evaluaciones', filtros); }
  evaluacion(id: number) { return this.get<Evaluacion>(`/evaluaciones/${id}`); }
  historial(id: number, page = 1) { return this.get<Paginated<Evaluacion>>(`/evaluaciones/trabajador/${id}/historial`, { page, size: 10 }); }
  crearImc(datos: ImcDatos) { return this.write<ImcDetalle>('POST', '/evaluaciones/imc', datos); }
  imc(id: number) { return this.get<ImcDetalle>(`/evaluaciones/imc/${id}`); }
  corregirImc(id: number, datos: Correccion<ImcDatos>) { return this.write<ImcDetalle>('PATCH', `/evaluaciones/imc/${id}`, datos); }
  crearSalto(datos: SaltoDatos) { return this.write<SaltoDetalle>('POST', '/evaluaciones/salto-vertical', datos); }
  salto(id: number) { return this.get<SaltoDetalle>(`/evaluaciones/salto-vertical/${id}`); }
  corregirSalto(id: number, datos: Correccion<SaltoDatos>) { return this.write<SaltoDetalle>('PATCH', `/evaluaciones/salto-vertical/${id}`, datos); }
  tipos() { return this.get<TipoEvaluacion[]>('/catalogos/tipos-evaluacion'); }
  tipo(id: number) { return this.get<TipoEvaluacion>(`/catalogos/tipos-evaluacion/${id}`); }
  clasificaciones() { return this.get<Clasificacion[]>('/catalogos/clasificaciones-imc'); }
  clasificacion(id: number) { return this.get<Clasificacion>(`/catalogos/clasificaciones-imc/${id}`); }
}
