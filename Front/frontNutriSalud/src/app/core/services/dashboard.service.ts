import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { map } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ApiResponse } from '../models/api.models';
import { DashboardGeneral } from '../models/dashboard.models';

@Injectable({ providedIn: 'root' })
export class DashboardService {
  private readonly http = inject(HttpClient);

  general() {
    return this.http.get<ApiResponse<DashboardGeneral>>(`${environment.apiUrl}/dashboard/general`)
      .pipe(map((response) => response.data));
  }
}
