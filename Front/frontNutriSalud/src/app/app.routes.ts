import { Routes } from '@angular/router';

export const routes: Routes = [
  {
    path: '',
    loadComponent: () => import('./layout/shell/shell.component').then((m) => m.ShellComponent),
    children: [
      {
        path: '',
        pathMatch: 'full',
        redirectTo: 'resumen',
      },
      {
        path: 'resumen',
        title: 'Resumen · NutriSalud',
        loadComponent: () => import('./features/resumen/resumen.page').then((m) => m.ResumenPage),
      },
      {
        path: 'evaluaciones',
        title: 'Evaluaciones · NutriSalud',
        loadComponent: () =>
          import('./features/evaluaciones/evaluaciones.page').then((m) => m.EvaluacionesPage),
      },
      {
        path: 'trabajadores',
        title: 'Trabajadores · NutriSalud',
        loadComponent: () =>
          import('./features/trabajadores/trabajadores.page').then((m) => m.TrabajadoresPage),
      },
      {
        path: 'reportes',
        title: 'Reportes · NutriSalud',
        loadComponent: () =>
          import('./features/reportes/reportes.page').then((m) => m.ReportesPage),
      },
      {
        path: 'historial',
        title: 'Historial · NutriSalud',
        loadComponent: () =>
          import('./features/historial/historial.page').then((m) => m.HistorialPage),
      },
      {
        path: 'perfil',
        title: 'Mi perfil · NutriSalud',
        loadComponent: () => import('./features/perfil/perfil.page').then((m) => m.PerfilPage),
      },
    ],
  },
  {
    path: 'login',
    title: 'Iniciar sesión · NutriSalud',
    loadComponent: () => import('./login/login.component').then((m) => m.LoginComponent),
  },
  {
    path: '**',
    redirectTo: 'resumen',
  },
];
