import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ActivatedRouteSnapshot, Router, RouterStateSnapshot, provideRouter } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';
import { AuthResponse, ApiResponse, PerfilResponse } from '../models/api.models';
import { authInterceptor } from '../interceptors/auth.interceptor';
import { authGuard } from '../guards/auth.guard';
import { navigationFor } from '../models/navigation';
import { AuthService } from './auth.service';

const api = environment.apiUrl;
const key = 'nutrisalud.access_token';
const profile: PerfilResponse = {
  id_usuario: 1, id_rol: 1, nombres: 'Admin', apellidos: 'Prueba', correo: 'admin@example.test',
  nombre_usuario: 'admin', activo: true, ultimo_acceso: null,
  fecha_creacion: '2026-12-04T10:00:00', fecha_actualizacion: '2026-12-04T10:00:00', rol: 'ADMINISTRADOR',
};
const { rol: _rol, ...usuario } = profile;
const tokenResponse: ApiResponse<AuthResponse> = {
  success: true, message: 'Sesión iniciada', data: { access_token: 'token-ficticio', token_type: 'bearer', usuario },
};
const profileResponse: ApiResponse<PerfilResponse> = { success: true, message: 'Perfil', data: profile };

describe('AuthService HTTP', () => {
  let auth: AuthService;
  let http: HttpTestingController;
  beforeEach(() => {
    sessionStorage.removeItem(key);
    TestBed.configureTestingModule({ providers: [
      provideRouter([]),
      provideHttpClient(withInterceptors([authInterceptor])), provideHttpClientTesting(),
    ] });
    http = TestBed.inject(HttpTestingController);
    auth = TestBed.inject(AuthService);
  });
  afterEach(() => { http.verify(); sessionStorage.removeItem(key); });

  async function login(): Promise<void> {
    const result = auth.login({ nombre_usuario: 'admin', password: 'ficticia' });
    const request = http.expectOne(`${api}/auth/login`);
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({ nombre_usuario: 'admin', password: 'ficticia' });
    expect(request.request.headers.has('Authorization')).toBe(false);
    request.flush(tokenResponse);
    await Promise.resolve();
    const me = http.expectOne(`${api}/auth/me`);
    expect(me.request.headers.get('Authorization')).toBe('Bearer token-ficticio');
    me.flush(profileResponse);
    expect(await result).toEqual(profile);
  }

  it('inicia sesión y obtiene rol real desde /me', async () => {
    await login();
    expect(auth.user()?.rol).toBe('ADMINISTRADOR');
    expect(sessionStorage.getItem(key)).toBe('token-ficticio');
    expect(auth.fullName()).toBe('Admin Prueba');
  });

  it('rechaza credenciales sin conservar token', async () => {
    const result = auth.login({ nombre_usuario: 'admin', password: 'incorrecta' });
    const rejected = result.catch((error: unknown) => error);
    http.expectOne(`${api}/auth/login`).flush({ success: false, message: 'Credenciales inválidas' },
      { status: 401, statusText: 'Unauthorized' });
    expect(await rejected).toBeTruthy();
    expect(auth.token()).toBeNull();
    expect(auth.user()).toBeNull();
  });

  it('actualiza el rol desde el servidor y limpia la sesión al salir', async () => {
    await login();
    const result = auth.restore();
    http.expectOne(`${api}/auth/me`).flush({ ...profileResponse, data: { ...profile, rol: 'EVALUADOR' } });
    expect((await result)?.rol).toBe('EVALUADOR');
    auth.clearSession();
    expect(sessionStorage.getItem(key)).toBeNull();
    expect(auth.user()).toBeNull();
  });

  it('no envía el token a URL externa y no cierra sesión por 403', async () => {
    await login();
    const client = TestBed.inject(HttpClient);
    const external = firstValueFrom(client.get('https://example.test/data'));
    const request = http.expectOne('https://example.test/data');
    expect(request.request.headers.has('Authorization')).toBe(false);
    request.flush({});
    await external;
    const denied = firstValueFrom(client.get(`${api}/evaluaciones`)).catch((error: unknown) => error);
    http.expectOne(`${api}/evaluaciones`).flush({}, { status: 403, statusText: 'Forbidden' });
    await denied;
    expect(auth.token()).toBe('token-ficticio');
  });

  it('limpia sesión cuando /me devuelve 401', async () => {
    await login();
    const result = auth.restore();
    http.expectOne(`${api}/auth/me`).flush({}, { status: 401, statusText: 'Unauthorized' });
    expect(await result).toBeNull();
    expect(auth.token()).toBeNull();
    expect(sessionStorage.getItem(key)).toBeNull();
  });

  it('redirige al login sin sesión', async () => {
    const route = { data: {} } as ActivatedRouteSnapshot;
    const result = await TestBed.runInInjectionContext(() => authGuard(route, {} as RouterStateSnapshot));
    expect(TestBed.inject(Router).serializeUrl(result as ReturnType<Router['createUrlTree']>)).toBe('/login');
    http.expectNone(`${api}/auth/me`);
  });

  it('rechaza navegación clínica para administrador', async () => {
    await login();
    const route = { data: { roles: ['MEDICO_OCUPACIONAL'] } } as unknown as ActivatedRouteSnapshot;
    const pending = TestBed.runInInjectionContext(() => authGuard(route, {} as RouterStateSnapshot));
    http.expectNone(`${api}/auth/me`);
    const result = await pending;
    expect(TestBed.inject(Router).serializeUrl(result as ReturnType<Router['createUrlTree']>)).toBe('/perfil');
  });

  it('no presenta módulos clínicos al administrador ni dashboard al evaluador', () => {
    expect(navigationFor('ADMINISTRADOR').map((item) => item.path)).not.toContain('/evaluaciones');
    expect(navigationFor('EVALUADOR').map((item) => item.path)).not.toContain('/resumen');
    expect(navigationFor('MEDICO_OCUPACIONAL').map((item) => item.path)).toContain('/evaluaciones');
  });
});
