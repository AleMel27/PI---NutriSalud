import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { environment } from '../../../environments/environment';
import { AnaliticaService } from './analitica.service';

describe('Descargas binarias de reportes', () => {
  let api: AnaliticaService; let http: HttpTestingController;
  beforeEach(() => { TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] }); api = TestBed.inject(AnaliticaService); http = TestBed.inject(HttpTestingController); });
  afterEach(() => http.verify());
  it('descarga PDF conservando filtros', async () => {
    const p = api.reporte('imc', { id_empresa: 2 }, 'pdf');
    const r = http.expectOne(q => q.url === environment.apiUrl + '/reportes/imc/pdf');
    expect(r.request.params.get('id_empresa')).toBe('2'); expect(r.request.responseType).toBe('blob');
    const b = new Blob(['%PDF-'], { type: 'application/pdf' }); r.flush(b); expect(await p).toBe(b);
  });
  it('descarga XLSX de seguimiento sin periodo', async () => {
    const p = api.reporteSeguimiento(1, {}, 'xlsx');
    const r = http.expectOne(q => q.url === environment.apiUrl + '/reportes/trabajadores/1/seguimiento/xlsx');
    expect(r.request.params.get('modo')).toBe('HISTORIAL'); expect(r.request.params.has('periodo')).toBe(false);
    const b = new Blob(['PK']); r.flush(b); expect(await p).toBe(b);
  });
});
