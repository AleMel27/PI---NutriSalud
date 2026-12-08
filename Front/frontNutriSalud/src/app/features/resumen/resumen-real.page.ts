import { DataTableComponent } from '../../shared/data-table/data-table.component';
import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { finalize } from 'rxjs';
import { AuthService } from '../../core/services/auth.service';
import { DashboardService } from '../../core/services/dashboard.service';
import { DashboardGeneral } from '../../core/models/dashboard.models';
import { apiErrorMessage } from '../../core/services/api-error';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-resumen-real-page', standalone: true,
  imports: [DataTableComponent, IconComponent],
  templateUrl: './resumen-real.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ResumenRealPage {
  readonly auth = inject(AuthService);
  private readonly dashboard = inject(DashboardService);
  private readonly destroyRef = inject(DestroyRef);
  readonly data = signal<DashboardGeneral | null>(null);
  readonly loading = signal(false);
  readonly error = signal('');
  readonly todayLabel = new Intl.DateTimeFormat('es-PE', {
    timeZone: 'America/Lima', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
  }).format(new Date());

  ngOnInit(): void { this.load(); }

  load(): void {
    if (this.loading()) return;
    this.loading.set(true);
    this.error.set('');
    this.data.set(null);
    this.dashboard.general().pipe(
      takeUntilDestroyed(this.destroyRef),
      finalize(() => this.loading.set(false)),
    ).subscribe({
      next: (data) => this.data.set(data),
      error: (error: unknown) => this.error.set(apiErrorMessage(error)),
    });
  }
}
