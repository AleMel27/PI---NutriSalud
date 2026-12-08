import { NavItem } from './nutrisalud.models';
import { Role } from './api.models';

export const GESTION: readonly Role[] = ['ADMINISTRADOR', 'MEDICO_OCUPACIONAL'];
export const CLINICA: readonly Role[] = ['MEDICO_OCUPACIONAL', 'EVALUADOR'];

interface RoleNavItem extends NavItem {
  roles?: readonly Role[];
}

const ITEMS: RoleNavItem[] = [
  { path: '/resumen', label: 'Resumen', icon: 'home', roles: GESTION },
  { path: '/evaluaciones', label: 'Evaluaciones', icon: 'clipboard', roles: CLINICA },
  { path: '/usuarios', label: 'Usuarios y roles', icon: 'user', roles: ['ADMINISTRADOR'] },
  { path: '/empresas', label: 'Empresas', icon: 'home' },
  { path: '/trabajadores', label: 'Trabajadores', icon: 'team' },
  { path: '/estadisticas', label: 'Estadísticas', icon: 'chart', roles: ['MEDICO_OCUPACIONAL'] },
  { path: '/notificaciones', label: 'Notificaciones', icon: 'bell', roles: GESTION },
  { path: '/auditoria', label: 'Auditoría', icon: 'clipboard', roles: ['ADMINISTRADOR'] },
  { path: '/reportes', label: 'Reportes', icon: 'chart', roles: GESTION },
  { path: '/historial', label: 'Historial', icon: 'activity', roles: CLINICA },
  { path: '/perfil', label: 'Mi perfil', icon: 'user' },
];

export function navigationFor(role: Role | undefined): NavItem[] {
  return role ? ITEMS.filter((item) => !item.roles || item.roles.includes(role)) : [];
}
