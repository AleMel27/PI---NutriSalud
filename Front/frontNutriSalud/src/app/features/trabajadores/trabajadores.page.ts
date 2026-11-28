import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { HealthStatus, Worker } from '../../core/models/nutrisalud.models';
import { NutriSaludStateService } from '../../core/services/nutrisalud-state.service';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-trabajadores-page',
  standalone: true,
  imports: [FormsModule, RouterLink, IconComponent, AvatarComponent],
  templateUrl: './trabajadores.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TrabajadoresPage {
  readonly state = inject(NutriSaludStateService);

  readonly showFilters = signal<boolean>(false);
  readonly companyFilter = signal<string>('Todas');
  readonly statusFilter = signal<'Todos' | HealthStatus>('Todos');
  readonly selectedWorkerForHistory = signal<Worker | null>(null);
  readonly showNewWorkerModal = signal<boolean>(false);

  readonly newName = signal<string>('');
  readonly newCompany = signal<string>('Andina Textiles');
  readonly newRole = signal<string>('');
  readonly newEmail = signal<string>('');
  readonly newImc = signal<string>('22.5');
  readonly newJump = signal<string>('36');

  readonly filteredWorkers = computed(() => {
    const query = this.state.globalSearchQuery().trim().toLowerCase();
    const company = this.companyFilter();
    const status = this.statusFilter();

    return this.state.workers().filter((worker) => {
      const matchesQuery =
        !query || `${worker.name} ${worker.company} ${worker.role}`.toLowerCase().includes(query);
      const matchesCompany = company === 'Todas' || worker.company === company;
      const matchesStatus = status === 'Todos' || worker.status === status;
      return matchesQuery && matchesCompany && matchesStatus;
    });
  });

  readonly selectedHistory = computed(() => {
    const worker = this.selectedWorkerForHistory();
    return worker ? this.state.historyForWorker(worker.id) : [];
  });

  toggleFilters(): void {
    this.showFilters.update((open) => !open);
  }

  clearFilters(): void {
    this.state.globalSearchQuery.set('');
    this.companyFilter.set('Todas');
    this.statusFilter.set('Todos');
  }

  openHistory(worker: Worker): void {
    this.selectedWorkerForHistory.set(worker);
  }

  closeHistory(): void {
    this.selectedWorkerForHistory.set(null);
  }

  openNewWorker(): void {
    this.showNewWorkerModal.set(true);
  }

  closeNewWorker(): void {
    this.showNewWorkerModal.set(false);
  }

  createWorker(): void {
    if (!this.newName().trim()) return;
    this.state.addWorker({
      name: this.newName(),
      company: this.newCompany(),
      role: this.newRole(),
      email: this.newEmail(),
      imc: Number(this.newImc()) || 22.5,
      jump: Number(this.newJump()) || 35,
    });
    this.newName.set('');
    this.newRole.set('');
    this.newEmail.set('');
    this.closeNewWorker();
  }
}
