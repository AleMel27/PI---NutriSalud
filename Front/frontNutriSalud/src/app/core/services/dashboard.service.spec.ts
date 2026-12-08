import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ApiResponse } from '../models/api.models';
import { DashboardGeneral } from '../models/dashboard.models';
import { DashboardService } from './dashboard.service';

describe('DashboardService', () => {
  it('consume el resumen real y conserva los valores cero y null', async () => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    const http = TestBed.inject(HttpTestingController);
    const service = TestBed.inject(DashboardService);
    const data: DashboardGeneral = {
      fecha_corte: '2026-12-07T20:00:00', evaluaciones: 0, trabajadores_unicos: 0,
      actuales: { id_empresa: null, empresas: { activos: 0, inactivos: 0 },
        trabajadores: { activos: 0, inactivos: 0 }, correos: { verificados: 0, no_verificados: 0 } },
      filtros_historicos: { desde: '2026-09-08T20:00:00', hasta: '2026-12-07T20:00:01' },
      por_tipo: [], por_periodo: [], notificaciones: null, evaluaciones_sin_evidencia: 0,
    };
    const result = firstValueFrom(service.general());
    const request = http.expectOne(`${environment.apiUrl}/dashboard/general`);
    expect(request.request.method).toBe('GET');
    const response: ApiResponse<DashboardGeneral> = { success: true, message: 'Dashboard general', data };
    request.flush(response);
    expect(await result).toEqual(data);
    http.verify();
  });
});
