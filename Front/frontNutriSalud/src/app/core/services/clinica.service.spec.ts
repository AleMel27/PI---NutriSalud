import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { environment } from '../../../environments/environment';
import { ClinicaService } from './clinica.service';
import { decimalValido, fechaApi } from './clinica-form';

describe('ClinicaService', () => {
  let api: ClinicaService; let http: HttpTestingController;
  const base = environment.apiUrl;
  beforeEach(() => { TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] }); api = TestBed.inject(ClinicaService); http = TestBed.inject(HttpTestingController); });
  afterEach(() => http.verify());
  it('envía OTP como texto conservando cero inicial', async () => {
    const datos = { id_trabajador: 1, correo_destino: 'persona@example.com', codigo: '012345' };
    const p = api.confirmar(datos); const req = http.expectOne(base + '/verificaciones-correo/confirmar');
    expect(req.request.method).toBe('POST'); expect(req.request.body).toEqual(datos);
    req.flush({ success: true, message: '', data: { estado: 'VERIFICADO' } }); expect((await p).estado).toBe('VERIFICADO');
  });
  it('registra autorización sin médico ni fecha de decisión del cliente', async () => {
    const datos = { id_trabajador: 1, estado: 'AUTORIZADO' as const, observacion: 'Prueba', fecha_vencimiento: null };
    const p = api.autorizar(datos); const req = http.expectOne(base + '/autorizaciones-salto-vertical');
    expect(req.request.body).toEqual(datos); req.flush({ success: true, message: '', data: { id_autorizacion: 1 } }); expect((await p).id_autorizacion).toBe(1);
  });
  it('envía IMC sin resultados calculados', async () => {
    const datos = { id_trabajador: 1, fecha_evaluacion: '2026-12-07T12:00:00', peso_kg: '75.00', talla_m: '1.75' };
    const p = api.crearImc(datos); const req = http.expectOne(base + '/evaluaciones/imc'); expect(req.request.body).toEqual(datos);
    req.flush({ success: true, message: '', data: { imc: '24.49' } }); expect((await p).imc).toBe('24.49');
  });
  it('conserva motivo de corrección y usa PATCH', async () => {
    const p = api.corregirSalto(2, { peso_kg: '76.00', motivo_correccion: 'Ajuste' }); const req = http.expectOne(base + '/evaluaciones/salto-vertical/2');
    expect(req.request.method).toBe('PATCH'); expect(req.request.body).toEqual({ peso_kg: '76.00', motivo_correccion: 'Ajuste' }); req.flush({ success: true, message: '', data: { id_evaluacion: 2 } }); expect((await p).id_evaluacion).toBe(2);
  });
  it('valida decimales y conserva hora sin offset', () => { expect(decimalValido('75.00', 20, 300, 2)).toBe(true); expect(decimalValido('75.001', 20, 300, 2)).toBe(false); expect(decimalValido('1e2', 20, 300, 2)).toBe(false); expect(fechaApi('2026-12-07T12:30')).toBe('2026-12-07T12:30:00'); });
});
