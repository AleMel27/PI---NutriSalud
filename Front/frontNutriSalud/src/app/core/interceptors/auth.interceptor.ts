import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError, timeout } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AuthService } from '../services/auth.service';

export const authInterceptor: HttpInterceptorFn = (request, next) => {
  const api = environment.apiUrl;
  if (request.url !== api && !request.url.startsWith(`${api}/`)) return next(request);

  const auth = inject(AuthService);
  const router = inject(Router);
  const isLogin = request.url === `${api}/auth/login`;
  const isProfile = request.url === `${api}/auth/me`;
  const token = isLogin ? null : auth.token();
  const authenticated = token
    ? request.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
    : request;

  return next(authenticated).pipe(
    timeout(15000),
    catchError((error: unknown) => {
      if (error instanceof HttpErrorResponse && error.status === 401 && token && auth.token() === token) {
        auth.clearSession('Tu sesión ya no es válida. Inicia sesión nuevamente.');
        // El login y el guard controlan por sí mismos la navegación al validar el perfil.
        if (!isProfile) void router.navigateByUrl('/login');
      }
      return throwError(() => error);
    }),
  );
};
