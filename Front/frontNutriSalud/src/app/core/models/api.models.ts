export interface ApiResponse<T> {
  success: true;
  message: string;
  data: T;
}

export interface ApiError {
  success: false;
  message: string;
  code: string;
}

export interface Paginated<T> {
  items: T[];
  page: number;
  size: number;
  total: number;
  total_pages: number;
}

export type Role = 'ADMINISTRADOR' | 'MEDICO_OCUPACIONAL' | 'EVALUADOR';
export const ROLE_LABELS: Record<Role, string> = {
  ADMINISTRADOR: 'Administrador',
  MEDICO_OCUPACIONAL: 'Médico ocupacional',
  EVALUADOR: 'Evaluador',
};

export interface LoginRequest {
  nombre_usuario: string;
  password: string;
}

export interface UsuarioResponse {
  id_usuario: number;
  id_rol: number;
  nombres: string;
  apellidos: string;
  correo: string;
  nombre_usuario: string;
  activo: boolean;
  ultimo_acceso: string | null;
  fecha_creacion: string;
  fecha_actualizacion: string;
}

export interface PerfilResponse extends UsuarioResponse {
  rol: Role;
}

export interface AuthResponse {
  access_token: string;
  token_type: 'bearer';
  usuario: UsuarioResponse;
}

export interface CambioPasswordRequest {
  password_actual: string;
  password_nuevo: string;
}
