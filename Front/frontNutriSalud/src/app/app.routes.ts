import { Routes } from '@angular/router';
import { authGuard } from './core/guards/auth.guard';
import { CLINICA, GESTION } from './core/models/navigation';

export const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./layout/shell/shell.component').then((m) => m.ShellComponent),
    canActivateChild: [authGuard],
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'resumen' },
      {
        path: 'resumen', title: 'Resumen · NutriSalud', data: { roles: GESTION },
        loadComponent: () => import('./features/resumen/resumen-real.page').then((m) => m.ResumenRealPage),
      },
      { path: 'evaluaciones', title: 'Evaluaciones · NutriSalud', data: { roles: CLINICA }, loadComponent: () => import('./features/evaluaciones/evaluaciones.page').then(m => m.EvaluacionesPage) },
      { path: 'usuarios', title: 'Usuarios y roles · NutriSalud', data: { roles: ['ADMINISTRADOR'] }, loadComponent: () => import('./features/usuarios/usuarios.page').then(m => m.UsuariosPage) },
      { path: 'empresas', title: 'Empresas · NutriSalud', loadComponent: () => import('./features/empresas/empresas.page').then(m => m.EmpresasPage) },
      { path: 'trabajadores', title: 'Trabajadores · NutriSalud', loadComponent: () => import('./features/trabajadores/trabajadores.page').then(m => m.TrabajadoresPage) },
      { path: 'trabajadores/:id', title: 'Detalle del trabajador · NutriSalud', loadComponent: () => import('./features/trabajadores/trabajador-detalle.page').then(m => m.TrabajadorDetallePage) },
      { path: 'reportes', title: 'Reportes · NutriSalud', data: { roles: GESTION }, loadComponent: () => import('./features/reportes/reportes-real.page').then(m => m.ReportesRealPage) },
      { path: 'estadisticas', title: 'Estadísticas · NutriSalud', data: { roles: ['MEDICO_OCUPACIONAL'] }, loadComponent: () => import('./features/estadisticas/estadisticas.page').then(m => m.EstadisticasPage) },
      { path: 'notificaciones', title: 'Notificaciones · NutriSalud', data: { roles: GESTION }, loadComponent: () => import('./features/consultas/consultas.page').then(m => m.ConsultasPage) },
      { path: 'auditoria', title: 'Auditoría · NutriSalud', data: { roles: ['ADMINISTRADOR'], auditoria: true }, loadComponent: () => import('./features/consultas/consultas.page').then(m => m.ConsultasPage) },
      { path: 'historial', title: 'Historial · NutriSalud', data: { roles: CLINICA }, loadComponent: () => import('./features/historial/historial.page').then(m => m.HistorialPage) },
      {
        path: 'perfil', title: 'Mi perfil · NutriSalud',
        loadComponent: () => import('./features/perfil/perfil.page').then((m) => m.PerfilPage),
      },
    ],
  },
  {
    path: 'login', title: 'Iniciar sesión · NutriSalud',
    loadComponent: () => import('./login/login.component').then((m) => m.LoginComponent),
  },
  { path: '**', redirectTo: 'resumen' },
];
