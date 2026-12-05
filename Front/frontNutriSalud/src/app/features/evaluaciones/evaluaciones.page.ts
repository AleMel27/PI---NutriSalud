import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { EvaluationType } from '../../core/models/nutrisalud.models';
import { NutriSaludStateService } from '../../core/services/nutrisalud-state.service';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-evaluaciones-page',
  standalone: true,
  imports: [FormsModule, RouterLink, IconComponent, AvatarComponent],
  templateUrl: './evaluaciones.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EvaluacionesPage {
  private readonly route = inject(ActivatedRoute);
  readonly state = inject(NutriSaludStateService);

  readonly type = signal<EvaluationType>('imc');
  readonly selectedWorkerId = signal<string>(this.state.workers()[0]?.id ?? '');
  readonly weight = signal<string>('68');
  readonly height = signal<string>('1.72');
  readonly reach = signal<string>('218');
  readonly jump = signal<string>('257');
  readonly notes = signal<string>('');
  readonly sendEmail = signal<boolean>(true);

  readonly selectedWorker = computed(() => {
    const id = this.selectedWorkerId();
    return this.state.workers().find((w) => w.id === id) ?? this.state.workers()[0];
  });

  readonly bmi = computed(() => {
    const w = Number(this.weight());
    const h = Number(this.height());
    return w > 0 && h > 0 ? w / h ** 2 : 0;
  });

  readonly bmiLabel = computed(() => {
    const value = this.bmi();
    if (value < 18.5) return 'Bajo peso';
    if (value < 25) return 'Rango saludable';
    if (value < 30) return 'Sobrepeso';
    return 'Obesidad';
  });

  readonly jumpHeight = computed(() => Math.max(0, Number(this.jump()) - Number(this.reach())));

  readonly jumpLabel = computed(() => {
    const value = this.jumpHeight();
    if (value >= 45) return 'Excelente';
    if (value >= 35) return 'Buen rendimiento';
    if (value >= 25) return 'Rendimiento medio';
    return 'Requiere seguimiento';
  });

  readonly scaleIndicatorLeft = computed(() => {
    if (this.type() === 'imc') {
      const percent = ((this.bmi() - 15) / 25) * 100;
      return `${Math.min(92, Math.max(4, percent))}%`;
    }
    const percent = (this.jumpHeight() / 60) * 100;
    return `${Math.min(92, Math.max(4, percent))}%`;
  });

  constructor() {
    this.route.queryParamMap.subscribe((params) => {
      const workerParam = params.get('trabajador');
      if (workerParam && this.state.workers().some((w) => w.id === workerParam)) {
        this.selectedWorkerId.set(workerParam);
      }
      const tipoParam = params.get('tipo');
      if (tipoParam === 'imc' || tipoParam === 'jump') {
        this.type.set(tipoParam);
      }
    });
  }

  setType(next: EvaluationType): void {
    this.type.set(next);
  }

  submit(): void {
    const worker = this.selectedWorker();
    if (!worker) return;

    const currentType = this.type();
    this.state.saveEvaluation({
      workerId: worker.id,
      type: currentType,
      value: currentType === 'imc' ? this.bmi() : this.jumpHeight(),
      classification: currentType === 'imc' ? this.bmiLabel() : this.jumpLabel(),
      notes: this.notes(),
      sendEmail: this.sendEmail(),
    });
    this.notes.set('');
  }
}
