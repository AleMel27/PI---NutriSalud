import { HttpErrorResponse } from '@angular/common/http';
import { TimeoutError } from 'rxjs';
import { ApiError } from '../models/api.models';

export function apiErrorMessage(error: unknown): string {
  if (error instanceof TimeoutError) return 'El servidor tardó demasiado. Intenta nuevamente.';
  if (error instanceof HttpErrorResponse) {
    if (error.status === 0) return 'No se pudo conectar con el servidor de NutriSalud.';
    if (error.status >= 500) return 'El servidor no está disponible. Intenta nuevamente.';
    const body = error.error as Partial<ApiError> | null;
    if (body?.success === false && typeof body.message === 'string') return body.message;
    if (error.status === 401) return 'Usuario o sesión no válidos.';
    if (error.status === 403) return 'No tienes permisos para esta operación.';
    if (error.status === 422) return 'Revisa los datos ingresados.';
  }
  return 'No se pudo completar la operación.';
}
