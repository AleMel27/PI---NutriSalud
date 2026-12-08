import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { PasswordModule } from 'primeng/password';
import { ButtonModule } from 'primeng/button';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { apiErrorMessage } from '../../core/services/api-error';
import { AuthService } from '../../core/services/auth.service';
import { AvatarComponent } from '../../shared/components/avatar/avatar.component';
import { IconComponent } from '../../shared/components/icon/icon.component';

@Component({
  selector: 'app-perfil-page', standalone: true,
  imports: [AvatarComponent, IconComponent, FormsModule, PasswordModule, ButtonModule],
  templateUrl: './perfil.page.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PerfilPage {
  readonly auth = inject(AuthService);
  private readonly feedback = inject(UiFeedbackService);
  readonly saving = signal(false);
  readonly error = signal('');
  actual = ''; nueva = ''; confirmar = '';
  private valid(value: string): boolean {
    return !!value.trim() && Array.from(value).length >= 6 && new TextEncoder().encode(value).length <= 72;
  }
  clear(): void { this.actual = ''; this.nueva = ''; this.confirmar = ''; this.error.set(''); }
  async savePassword(): Promise<void> {
    if (this.saving()) return;
    this.error.set('');
    const msg = !this.valid(this.actual) || !this.valid(this.nueva)
      ? 'Ingresa contraseñas de al menos 6 caracteres y como máximo 72 bytes UTF-8.'
      : this.actual === this.nueva ? 'La nueva contraseña debe ser diferente de la actual.'
      : this.nueva !== this.confirmar ? 'Las contraseñas nuevas no coinciden.' : '';
    if (msg) { this.error.set(msg); this.feedback.warn(msg); return; }
    this.saving.set(true);
    try {
      await this.auth.changePassword({password_actual: this.actual, password_nuevo: this.nueva});
      this.clear(); this.feedback.success('Contraseña actualizada correctamente.');
    } catch (e) { const message = apiErrorMessage(e); this.error.set(message); this.feedback.error(message); }
    finally { this.actual = ''; this.nueva = ''; this.confirmar = ''; this.saving.set(false); }
  }
}
