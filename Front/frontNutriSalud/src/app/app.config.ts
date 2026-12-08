import { providePrimeNG } from 'primeng/config';
import { definePreset } from '@primeuix/themes';
import Aura from '@primeuix/themes/aura';
import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideRouter } from '@angular/router';
import { authInterceptor } from './core/interceptors/auth.interceptor';
import { routes } from './app.routes';

const NutriSaludTheme = definePreset(Aura, {
  semantic: { primary: { 50: '#effaf5', 100: '#d7f3e6', 200: '#b1e6ce', 300: '#7dd5b2', 400: '#45b88d', 500: '#16896c', 600: '#10765b', 700: '#0e604c', 800: '#114c3d', 900: '#123f34', 950: '#092820' } },
});

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideHttpClient(withInterceptors([authInterceptor])),
    provideRouter(routes),
    providePrimeNG({
      theme: { preset: NutriSaludTheme, options: { darkModeSelector: false } },
      translation: {
        firstDayOfWeek: 1,
        dayNames: ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'],
        dayNamesShort: ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'],
        dayNamesMin: ['Do', 'Lu', 'Ma', 'Mi', 'Ju', 'Vi', 'Sá'],
        monthNames: ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'],
        monthNamesShort: ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'],
        today: 'Hoy', weekHeader: 'Sem', dateFormat: 'dd/mm/yy',
        clear: 'Limpiar', apply: 'Aplicar', emptyMessage: 'Sin opciones disponibles', emptyFilterMessage: 'No se encontraron resultados',
        emptySearchMessage: 'No se encontraron resultados',
        chooseDate: 'Elegir fecha', chooseMonth: 'Elegir mes', chooseYear: 'Elegir año', prevMonth: 'Mes anterior', nextMonth: 'Mes siguiente', prevYear: 'Año anterior', nextYear: 'Año siguiente', prevDecade: 'Década anterior', nextDecade: 'Década siguiente',
        aria: { firstPageLabel: 'Primera página', lastPageLabel: 'Última página', nextPageLabel: 'Siguiente página', prevPageLabel: 'Página anterior', pageLabel: 'Página {page}', rowsPerPageLabel: 'Filas por página' },
      },
    }),
  ],
};
