import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../core/services/auth.service';
import { apiErrorMessage } from '../core/services/api-error';
import { IconComponent } from '../shared/components/icon/icon.component';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [ReactiveFormsModule, IconComponent],
  templateUrl: './login.component.html',
  styleUrl: './login.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LoginComponent {
  private readonly fb = inject(FormBuilder);
  private readonly router = inject(Router);
  private readonly auth = inject(AuthService);
  private readonly destroyRef = inject(DestroyRef);

  readonly submitted = signal(false);
  readonly loading = signal(false);
  readonly authError = this.auth.message;
  readonly showPassword = signal(false);
  readonly loginForm = this.fb.nonNullable.group({
    nombre_usuario: ['', [Validators.required, Validators.maxLength(40)]],
    contrasena: ['', [Validators.required, Validators.minLength(6)]],
  });

  get usuarioControl() { return this.loginForm.controls.nombre_usuario; }
  get contrasenaControl() { return this.loginForm.controls.contrasena; }

  togglePasswordVisibility(): void { this.showPassword.update((visible) => !visible); }
  clearAuthError(): void { this.authError.set(''); }

  async onSubmit(): Promise<void> {
    if (this.loading()) return;
    this.submitted.set(true);
    this.clearAuthError();
    this.usuarioControl.setValue(this.usuarioControl.value.trim());
    if (this.loginForm.invalid) {
      this.loginForm.markAllAsTouched();
      return;
    }
    const { nombre_usuario, contrasena } = this.loginForm.getRawValue();
    this.loading.set(true);
    try {
      const user = await this.auth.login({ nombre_usuario, password: contrasena });
      this.contrasenaControl.reset();
      if (!this.destroyRef.destroyed) {
        await this.router.navigateByUrl(user.rol === 'EVALUADOR' ? '/perfil' : '/resumen');
      }
    } catch (error) {
      if (!this.destroyRef.destroyed) this.authError.set(apiErrorMessage(error));
    } finally {
      this.loading.set(false);
    }
  }
}
