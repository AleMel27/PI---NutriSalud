import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { NavItem } from '../../core/models/nutrisalud.models';
import { NutriSaludStateService } from '../../core/services/nutrisalud-state.service';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';
import { IconComponent } from '../../shared/components/icon/icon.component';
import { ToastComponent } from '../../shared/components/toast/toast.component';

const TITLE_MAP: Record<string, string> = {
  '/resumen': 'Resumen',
  '/evaluaciones': 'Evaluaciones',
  '/trabajadores': 'Trabajadores',
  '/reportes': 'Reportes',
  '/historial': 'Historial',
  '/perfil': 'Mi perfil',
};

@Component({
  selector: 'app-shell',
  standalone: true,
  imports: [
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
    IconComponent,
    AvatarComponent,
    ToastComponent,
  ],
  templateUrl: './shell.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ShellComponent {
  private readonly router = inject(Router);
  readonly state = inject(NutriSaludStateService);

  readonly mobileTitle = signal<string>('Resumen');
  readonly notificationsOpen = signal(false);

  readonly navItems: NavItem[] = [
    { path: '/resumen', label: 'Resumen', icon: 'home' },
    { path: '/evaluaciones', label: 'Evaluaciones', icon: 'clipboard', showBadge: true },
    { path: '/trabajadores', label: 'Trabajadores', icon: 'team' },
    { path: '/reportes', label: 'Reportes', icon: 'chart' },
    { path: '/perfil', label: 'Mi perfil', icon: 'user' },
  ];

  constructor() {
    this.syncTitleFromUrl(this.router.url);
    this.router.events
      .pipe(filter((event): event is NavigationEnd => event instanceof NavigationEnd))
      .subscribe((event) => {
        this.syncTitleFromUrl(event.urlAfterRedirects);
      });
  }

  onGlobalSearch(value: string): void {
    this.state.globalSearchQuery.set(value);
  }

  submitGlobalSearch(): void {
    if (!this.router.url.startsWith('/trabajadores')) {
      void this.router.navigate(['/trabajadores']);
    }
  }

  openHelp(): void {
    this.state.notify('Centro de ayuda abierto en modo demostración.');
  }

  openNotifications(): void {
    this.notificationsOpen.update((open) => !open);
  }

  closeNotifications(): void {
    this.notificationsOpen.set(false);
  }

  private syncTitleFromUrl(url: string): void {
    const cleanPath = '/' + (url.split('?')[0].split('/')[1] || 'resumen');
    this.mobileTitle.set(TITLE_MAP[cleanPath] ?? 'NutriSalud');
  }
}
