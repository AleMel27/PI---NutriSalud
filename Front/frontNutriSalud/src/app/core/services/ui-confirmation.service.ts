import { Injectable, OnDestroy, inject } from '@angular/core';
import { ConfirmationService } from 'primeng/api';

@Injectable()
export class UiConfirmationService implements OnDestroy {
  private readonly prime = inject(ConfirmationService);
  private pending?: (accepted: boolean) => void;

  ask(header: string, message: string, label: string, danger = false): Promise<boolean> {
    if (this.pending) return Promise.resolve(false);
    return new Promise<boolean>(resolve => {
      this.pending = resolve;
      this.prime.confirm({
        key: 'nutrisalud-confirm', header, message,
        rejectButtonProps: { label: 'Cancelar', severity: 'secondary', outlined: true },
        acceptButtonProps: { label, severity: danger ? 'danger' : 'success' },
        accept: () => this.finish(true), reject: () => this.finish(false)
      });
    });
  }

  finish(accepted = false): void {
    const resolve = this.pending;
    this.pending = undefined;
    resolve?.(accepted);
  }

  ngOnDestroy(): void { this.finish(false); }
}
