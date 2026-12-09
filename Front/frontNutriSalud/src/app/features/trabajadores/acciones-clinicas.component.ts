import { TextareaModule } from 'primeng/textarea';
import { SelectModule } from 'primeng/select';
import { InputOtpModule } from 'primeng/inputotp';
import { DialogModule } from 'primeng/dialog';
import { ButtonModule } from 'primeng/button';
import { ChangeDetectionStrategy, Component, inject, input, output, signal } from '@angular/core';
import { UiFeedbackService } from '../../core/services/ui-feedback.service';
import { UiConfirmationService } from '../../core/services/ui-confirmation.service';
import { EstadoAutorizacionPipe } from '../../shared/pipes/estado-autorizacion.pipe';
import { FechaLimaPipe } from '../../shared/pipes/fecha-lima.pipe';
import { DatePickerModule } from 'primeng/datepicker';
import { FutureCalendarNavigationDirective } from '../../shared/directives/future-calendar-navigation.directive';
import { FormsModule } from '@angular/forms';
import { Trabajador } from '../../core/models/administracion.models';
import { EstadoMedico } from '../../core/models/clinica.models';
import { ClinicaService } from '../../core/services/clinica.service';
import { AuthService } from '../../core/services/auth.service';
import { apiErrorMessage } from '../../core/services/api-error';
import { ahoraLima } from '../../core/services/clinica-form';

@Component({
  selector: 'app-acciones-clinicas', standalone: true, imports: [ButtonModule, DialogModule, InputOtpModule, SelectModule, TextareaModule, FutureCalendarNavigationDirective, DatePickerModule, FormsModule, EstadoAutorizacionPipe, FechaLimaPipe],
  templateUrl: './acciones-clinicas.component.html', changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AccionesClinicasComponent {
  readonly worker = input.required<Trabajador>();
  readonly mode = input.required<'otp' | 'autorizacion'>();
  readonly closed = output<boolean>();
  readonly auth = inject(AuthService);
  private readonly api = inject(ClinicaService);
  private readonly feedback = inject(UiFeedbackService);
  private readonly confirmation = inject(UiConfirmationService);
  readonly busy = signal(false);
  readonly error = signal('');
  
  readonly estado = signal<EstadoMedico | null>(null);
  readonly invalidDate = signal(false);
  readonly minDate = signal(new Date(ahoraLima()));
  readonly requested = signal(false);
  readonly resendAt = signal(0);
  readonly now = signal(Date.now());
  private timer?: ReturnType<typeof setInterval>;
  readonly decisionOptions = [{label:'Autorizar',value:'AUTORIZADO'}, {label:'No autorizar',value:'NO_AUTORIZADO'}];
  codigo = '';
  decision: 'AUTORIZADO' | 'NO_AUTORIZADO' = 'AUTORIZADO';
  observacion = '';
  vencimiento: Date | null = null;
  refreshMinimum(): void { this.minDate.set(new Date(ahoraLima())); }
  changeExpiry(value: Date | null): void { this.vencimiento = value; this.invalidDate.set(false); this.error.set(''); }
  private expiry(): string {
    const d = this.vencimiento;
    if (!(d instanceof Date) || !Number.isFinite(d.getTime())) return '';
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00`;
  }
  ngOnInit(): void {
    if (this.mode() === 'autorizacion') void this.load();
    else this.timer = setInterval(() => this.now.set(Date.now()), 1000);
  }
  ngOnDestroy(): void { if (this.timer) clearInterval(this.timer); }
  close(): void { if (!this.busy()) this.closed.emit(false); }
  private datos() { return { id_trabajador: this.worker().id_trabajador, correo_destino: this.worker().correo }; }
  async send(resend: boolean): Promise<void> {
    if (this.busy() || (resend && this.now() < this.resendAt())) return;
    this.busy.set(true); this.error.set(''); 
    try {
      if (resend) await this.api.reenviar(this.datos()); else await this.api.solicitar(this.datos());
      this.codigo = ''; this.requested.set(true); this.resendAt.set(Date.now() + 60_000);
      this.feedback.info('Código solicitado. Revisa el correo registrado.');
    } catch (e) { const msg = apiErrorMessage(e); this.error.set(msg); this.feedback.error(msg); }
    finally { this.busy.set(false); }
  }
  async confirm(): Promise<void> {
    if (this.busy() || !/^[0-9]{6}$/.test(this.codigo)) return;
    this.busy.set(true); this.error.set(''); 
    try {
      const response = await this.api.confirmar({ ...this.datos(), codigo: this.codigo });
      if (response.estado === 'VERIFICADO') { this.codigo = ''; this.closed.emit(true); }
      else this.error.set('El correo todavía no está verificado.');
    } catch (e) { const msg = apiErrorMessage(e); this.error.set(msg); this.feedback.error(msg); }
    finally { this.busy.set(false); }
  }
  async load(): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true); this.error.set(''); this.estado.set(null);
    try {
      const id = this.worker().id_trabajador;
      this.estado.set(await this.api.estado(id));
    } catch (e) { const msg = apiErrorMessage(e); this.error.set(msg); this.feedback.error(msg); }
    finally { this.busy.set(false); }
  }
  async save(): Promise<void> {
    const estado = this.estado()?.estado;
    if (this.busy() || this.auth.user()?.rol !== 'MEDICO_OCUPACIONAL' || !estado) return;
    this.error.set(''); this.invalidDate.set(false);
    if (!this.observacion.trim()) {
      const msg = 'Introduce una observación médica.'; this.error.set(msg); this.feedback.warn(msg); return;
    }
    const revocando = estado === 'AUTORIZADO';
    const decision = revocando ? 'NO_AUTORIZADO' : this.decision;
    const expiry = this.expiry();
    if (decision === 'AUTORIZADO' && (!expiry || expiry <= ahoraLima())) {
      const msg = 'Selecciona una fecha y hora posteriores a las actuales de Perú.';
      this.invalidDate.set(true); this.error.set(msg); this.feedback.warn(msg, 'Fecha de vencimiento inválida'); return;
    }
    if (revocando) {
      this.busy.set(true);
      const accepted = await this.confirmation.ask('¿Revocar autorización médica?',
        'Se bloquearán nuevas evaluaciones de salto vertical. El historial se conservará.',
        'Revocar autorización', true);
      this.busy.set(false);
      if (!accepted || this.auth.user()?.rol !== 'MEDICO_OCUPACIONAL' || this.estado()?.estado !== 'AUTORIZADO') return;
    }
    this.busy.set(true); this.error.set(''); 
    try {
      await this.api.autorizar({ id_trabajador: this.worker().id_trabajador, estado: decision, observacion: this.observacion.trim(), fecha_vencimiento: decision === 'AUTORIZADO' ? expiry : null });
      this.observacion = ''; this.vencimiento = null;
      this.feedback.success(revocando ? 'Autorización revocada.' : decision === 'AUTORIZADO' ? 'Autorización registrada.' : 'Decisión de no autorizar registrada.');
    } catch (e) { const msg = apiErrorMessage(e); this.error.set(msg); this.feedback.error(msg); return; }
    finally { this.busy.set(false); }
    // El padre cierra el modal y actualiza el estado de autorización.
    // false indica que no fue una verificación OTP.
    this.closed.emit(false);
  }
}
