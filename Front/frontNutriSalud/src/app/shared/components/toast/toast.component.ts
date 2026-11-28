import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { NutriSaludStateService } from '../../../core/services/nutrisalud-state.service';
import { IconComponent } from '../icon/icon.component';

@Component({
  selector: 'app-toast',
  standalone: true,
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (state.toastMessage(); as message) {
      <div class="toast" role="status">
        <span>
          <app-icon name="check" [size]="18" />
        </span>
        <p>{{ message }}</p>
        <button type="button" (click)="state.clearToast()" aria-label="Cerrar notificación">
          ×
        </button>
      </div>
    }
  `,
})
export class ToastComponent {
  readonly state = inject(NutriSaludStateService);
}
