import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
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

  readonly submitted = signal(false);
  readonly authError = signal('');
  readonly showPassword = signal(false);

  readonly loginForm = this.fb.nonNullable.group({
    correo: ['', [Validators.required, Validators.email]],
    contrasena: ['', [Validators.required, Validators.minLength(6)]],
  });

  get correoControl() {
    return this.loginForm.controls.correo;
  }

  get contrasenaControl() {
    return this.loginForm.controls.contrasena;
  }

  togglePasswordVisibility(): void {
    this.showPassword.update((visible) => !visible);
  }

  clearAuthError(): void {
    if (this.authError()) {
      this.authError.set('');
    }
  }

  onSubmit(): void {
    this.submitted.set(true);
    this.authError.set('');

    if (this.loginForm.invalid) {
      this.loginForm.markAllAsTouched();
      return;
    }

    const { correo, contrasena } = this.loginForm.getRawValue();

    if (correo.trim() === 'valeria@nutrisalud.com' && contrasena === '123456') {
      void this.router.navigate(['/resumen']);
      return;
    }

    this.authError.set('Correo o contraseña incorrectos');
  }
}
