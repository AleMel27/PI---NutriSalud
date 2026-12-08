import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { environment } from '../../../environments/environment';
import { AnaliticaService, parametros } from './analitica.service';
import { intervalo } from './analitica-form';
import { navigationFor } from '../models/navigation';
describe('AnaliticaService', () => {
  let api: AnaliticaService; let http: HttpTestingController;
  beforeEach(() => { TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] }); api = TestBed.inject(AnaliticaService); http = TestBed.inject(HttpTestingController); });
  afterEach(() => http.verify());
  it('conserva filtros clínicos y estadísticas null', async () => {
    const p = api.imc({ id_empresa: 2, modo: 'ULTIMA_EN_PERIODO' });
    const r = http.expectOne(q => q.url === environment.apiUrl + '/dashboard/imc');
    expect(r.request.params.get('id_empresa')).toBe('2'); expect(r.request.params.get('modo')).toBe('ULTIMA_EN_PERIODO');
    r.flush({ success: true, message: '', data: { imc: { promedio: null } } }); expect((await p).imc.promedio).toBeNull();
  });
  it('seguimiento fuerza historial y no envía periodo', async () => {
    const p = api.seguimiento(3, {}); const r = http.expectOne(q => q.url === environment.apiUrl + '/dashboard/trabajadores/3/seguimiento');
    expect(r.request.params.get('modo')).toBe('HISTORIAL'); expect(r.request.params.has('periodo')).toBe(false);
    r.flush({ success: true, message: '', data: { serie_imc: [] } }); expect((await p).serie_imc).toEqual([]);
  });
  it('descarga JSON directo como Blob', async () => {
    const p = api.reporte('general', {}); const r = http.expectOne(environment.apiUrl + '/reportes/general');
    expect(r.request.responseType).toBe('blob'); const blob = new Blob(['{}'], {type: 'application/json'}); r.flush(blob); expect(await p).toBe(blob);
  });
  it('notificaciones filtra estado y página', async () => {
    const p = api.notificaciones({page: 2, size: 10, estado: 'ERROR'}); const r = http.expectOne(q => q.url === environment.apiUrl + '/notificaciones-correo');
    expect(r.request.params.get('estado')).toBe('ERROR'); expect(r.request.params.get('page')).toBe('2'); r.flush({success:true,message:'',data:{items:[]}}); expect((await p).items).toEqual([]);
  });
  it('auditoría usa la ruta restringida', async () => {
    const p = api.auditorias({page:1,size:10}); const r = http.expectOne(q => q.url === environment.apiUrl + '/auditorias'); r.flush({success:true,message:'',data:{items:[]}}); expect((await p).items).toEqual([]);
  });
  it('omite filtros vacíos y conserva fechas de Lima', () => { expect(parametros({desde:undefined,estado:'',page:1}).keys()).toEqual(['page']); expect(intervalo('2026-01-01T10:00','2026-01-02T10:00')).toEqual({desde:'2026-01-01T10:00:00',hasta:'2026-01-02T10:00:00'}); expect(() => intervalo('2026-01-02T10:00','2026-01-01T10:00')).toThrow(); });
  it('limita estadísticas, auditoría y reportes por rol', () => { const paths = (r: 'ADMINISTRADOR' | 'MEDICO_OCUPACIONAL' | 'EVALUADOR') => navigationFor(r).map(x => x.path); expect(paths('MEDICO_OCUPACIONAL')).toContain('/estadisticas'); expect(paths('ADMINISTRADOR')).not.toContain('/estadisticas'); expect(paths('ADMINISTRADOR')).toContain('/auditoria'); expect(paths('MEDICO_OCUPACIONAL')).not.toContain('/auditoria'); expect(paths('EVALUADOR')).not.toContain('/notificaciones'); expect(paths('EVALUADOR')).not.toContain('/reportes'); });
});
