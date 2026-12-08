import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ApiResponse, AuthResponse, CambioPasswordRequest, LoginRequest, PerfilResponse, ROLE_LABELS,
} from '../models/api.models';
import { apiErrorMessage } from './api-error';

const SESSION_KEY = 'nutrisalud.access_token';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly storedToken = signal(this.readToken());
  private readonly currentUser = signal<PerfilResponse | null>(null);

  private profileAt = 0;
  private pendingProfile: Promise<PerfilResponse | null> | null = null;

  readonly token = this.storedToken.asReadonly();
  readonly user = this.currentUser.asReadonly();
  readonly message = signal('');
  readonly fullName = computed(() => {
    const user = this.user();
    return user ? `${user.nombres} ${user.apellidos}` : '';
  });
  readonly initials = computed(() => {
    const user = this.user();
    return user ? `${user.nombres[0] ?? ''}${user.apellidos[0] ?? ''}`.toUpperCase() : '';
  });
  readonly roleLabel = computed(() => {
    const user = this.user();
    return user ? ROLE_LABELS[user.rol] : '';
  });

  async login(datos: LoginRequest): Promise<PerfilResponse> {
    this.clearSession();
    const response = await firstValueFrom(this.http.post<ApiResponse<AuthResponse>>(
      `${environment.apiUrl}/auth/login`, datos,
    ));
    const token = response.data.access_token;
    if (!token || response.data.token_type !== 'bearer') throw new Error('Token inválido');
    this.setToken(token);
    try {
      return await this.loadProfile(token);
    } catch (error) {
      if (this.token() === token) this.clearSession();
      throw error;
    }
  }

  // Reutiliza el perfil durante navegación; el backend autoriza cada petición.
  ensureProfile(): Promise<PerfilResponse | null> {
    if (!this.token()) return Promise.resolve(null);
    const user = this.user();
    if (user && Date.now() - this.profileAt < 60_000) return Promise.resolve(user);
    if (this.pendingProfile) return this.pendingProfile;
    const request = this.restore().finally(() => {
      if (this.pendingProfile === request) this.pendingProfile = null;
    });
    this.pendingProfile = request;
    return request;
  }

  // Validación explícita en el servidor.
  async restore(): Promise<PerfilResponse | null> {
    const token = this.token();
    if (!token) return null;
    try {
      return await this.loadProfile(token);
    } catch (error) {
      if (this.token() === token) this.clearSession(apiErrorMessage(error));
      return null;
    }
  }

  changePassword(datos: CambioPasswordRequest): Promise<ApiResponse<null>> {
    return firstValueFrom(this.http.patch<ApiResponse<null>>(`${environment.apiUrl}/auth/password`, datos));
  }

  clearSession(message = ''): void {
    this.setToken(null);
    this.currentUser.set(null);
    this.profileAt = 0;
    this.pendingProfile = null;
    this.message.set(message);
  }

  private async loadProfile(token: string): Promise<PerfilResponse> {
    const response = await firstValueFrom(this.http.get<ApiResponse<PerfilResponse>>(
      `${environment.apiUrl}/auth/me`,
    ));
    const profile = response.data;
    if (this.token() !== token || !profile.activo || !Object.hasOwn(ROLE_LABELS, profile.rol)) {
      throw new Error('Sesión inválida');
    }
    this.currentUser.set(profile);
    this.profileAt = Date.now();
    return profile;
  }

  private readToken(): string | null {
    try { return sessionStorage.getItem(SESSION_KEY); }
    catch { return null; }
  }

  private setToken(token: string | null): void {
    this.storedToken.set(token);
    try {
      if (token) sessionStorage.setItem(SESSION_KEY, token);
      else sessionStorage.removeItem(SESSION_KEY);
    } catch {
      // Si el navegador bloquea el almacenamiento, la sesión queda solo en memoria.
    }
  }
}
