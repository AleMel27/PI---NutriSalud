import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom, map } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ApiResponse, Paginated } from '../models/api.models';
import { DashboardImc, DashboardSalto, Seguimiento, FiltrosAnalitica, TipoReporte, NotificacionResumen, AuditoriaResumen } from '../models/analitica.models';

export function parametros(filtros: object): HttpParams {
  let params = new HttpParams();
  for (const [key, value] of Object.entries(filtros)) {
    if (value !== undefined && value !== null && value !== '') params = params.set(key, String(value));
  }
  return params;
}

@Injectable({ providedIn: 'root' })
export class AnaliticaService {
  private readonly http = inject(HttpClient);
  private readonly base = environment.apiUrl;
  private get<T>(path: string, filtros: object = {}) {
    return firstValueFrom(this.http.get<ApiResponse<T>>(this.base + path, { params: parametros(filtros) }).pipe(map(r => r.data)));
  }
  imc(f: FiltrosAnalitica) { return this.get<DashboardImc>('/dashboard/imc', f); }
  salto(f: FiltrosAnalitica) { return this.get<DashboardSalto>('/dashboard/salto-vertical', f); }
  seguimiento(id: number, f: Pick<FiltrosAnalitica, 'desde' | 'hasta'>) { return this.get<Seguimiento>(`/dashboard/trabajadores/${id}/seguimiento`, { ...f, modo: 'HISTORIAL' }); }
  reporte(tipo: TipoReporte, f: FiltrosAnalitica) {
    // Reportes devuelven JSON directo, no el envelope success/data.
    return firstValueFrom(this.http.get(`${this.base}/reportes/${tipo}`, { params: parametros(f), responseType: 'blob' }));
  }
  notificaciones(f: { page: number; size: number; estado?: string; tipo?: string }) { return this.get<Paginated<NotificacionResumen>>('/notificaciones-correo', f); }
  notificacion(id: number) { return this.get<NotificacionResumen>(`/notificaciones-correo/${id}`); }
  auditorias(f: { page: number; size: number; accion?: string; entidad?: string }) { return this.get<Paginated<AuditoriaResumen>>('/auditorias', f); }
  auditoria(id: number) { return this.get<AuditoriaResumen>(`/auditorias/${id}`); }
}
