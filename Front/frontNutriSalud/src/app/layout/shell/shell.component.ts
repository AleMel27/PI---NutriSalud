import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { ToastModule } from 'primeng/toast';
import { ConfirmDialogModule } from 'primeng/confirmdialog';
import { ConfirmationService } from 'primeng/api';
import { UiConfirmationService } from '../../core/services/ui-confirmation.service';
import { MessageService } from 'primeng/api';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AuthService } from '../../core/services/auth.service';
import { navigationFor } from '../../core/models/navigation';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';
import { IconComponent } from '../../shared/components/icon/icon.component';

const TITLE_MAP: Record<string, string> = {
  '/resumen': 'Resumen',
  '/evaluaciones': 'Evaluaciones',
  '/usuarios': 'Usuarios y roles',
  '/empresas': 'Empresas',
  '/trabajadores': 'Trabajadores',
  '/reportes': 'Reportes',
  '/estadisticas': 'Estadísticas',
  '/notificaciones': 'Notificaciones',
  '/auditoria': 'Auditoría',
  '/historial': 'Historial',
  '/perfil': 'Mi perfil',
};

@Component({
  selector: 'app-shell',
  standalone: true,
  imports: [
    RouterOutlet,
    ToastModule,
    ConfirmDialogModule,
    RouterLink,
    RouterLinkActive,
    IconComponent,
    AvatarComponent,
  ],
  providers: [MessageService, UiFeedbackService, ConfirmationService, UiConfirmationService],
  templateUrl: './shell.component.html',
  styles: `
    .logout-button {
      width: 100%;
      min-height: 38px;
      margin-top: 8px;
      padding: 0 12px;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 7px;
      border: 1px solid #cce6d8;
      border-radius: 10px;
      color: var(--accent);
      background: var(--accent-soft);
      font-size: 12px;
      font-weight: 650;
      transition:
        background 0.15s ease,
        color 0.15s ease,
        border-color 0.15s ease;
    }

    .logout-button:hover {
      border-color: var(--accent);
      color: white;
      background: var(--accent);
    }

    .logout-button:active {
      background: var(--accent-strong);
      border-color: var(--accent-strong);
    }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ShellComponent {
  private readonly router = inject(Router);
  readonly auth = inject(AuthService);
  private readonly feedback = inject(UiFeedbackService);
  readonly confirmation = inject(UiConfirmationService);
  readonly mobileTitle = signal('NutriSalud');
  readonly navItems = computed(() => navigationFor(this.auth.user()?.rol));

  constructor() {
    this.syncTitleFromUrl(this.router.url);
    this.router.events.pipe(
      filter((event): event is NavigationEnd => event instanceof NavigationEnd),
      takeUntilDestroyed(),
    ).subscribe((event) => this.syncTitleFromUrl(event.urlAfterRedirects));
  }

  logout(): void {
    this.feedback.clear();
    this.auth.clearSession();
    void this.router.navigateByUrl('/login');
  }

  private syncTitleFromUrl(url: string): void {
    const cleanPath = '/' + (url.split('?')[0].split('/')[1] || 'resumen');
    this.mobileTitle.set(TITLE_MAP[cleanPath] ?? 'NutriSalud');
  }
}
