import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { AdministracionService } from './administracion.service';
import { environment } from '../../../environments/environment';
import { boolFilter, optionalText } from './administracion-form';

describe('AdministracionService', () => {
  let api: AdministracionService;
  let http: HttpTestingController;
  const base = environment.apiUrl;
  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    api = TestBed.inject(AdministracionService);
    http = TestBed.inject(HttpTestingController);
  });
  afterEach(() => http.verify());
  it('conserva filtros false y omite indefinidos', async () => {
    const response = api.trabajadores({ page: 2, size: 10, activo: false, id_empresa: 3 });
    const req = http.expectOne(r => r.url === `${base}/trabajadores`);
    expect(req.request.params.get('activo')).toBe('false');
    expect(req.request.params.get('id_empresa')).toBe('3');
    expect(req.request.params.has('busqueda')).toBe(false);
    expect(req.request.params.get('page')).toBe('2');
    const data = { items: [], page: 2, size: 10, total: 0, total_pages: 0 };
    req.flush({ success: true, message: '', data });
    expect(await response).toEqual(data);
  });
  it('registra empresa con campos opcionales nulos', async () => {
    const datos = { ruc: '01234567890', razon_social: 'Empresa ficticia', nombre_contacto: null, correo_contacto: null, telefono: null, direccion: null };
    const response = api.crearEmpresa(datos);
    const req = http.expectOne(`${base}/empresas`);
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual(datos);
    req.flush({ success: true, message: '', data: { ...datos, id_empresa: 1, activo: true } });
    expect((await response).id_empresa).toBe(1);
  });
  it('envía cambio de estado sin datos clínicos', async () => {
    const response = api.estadoTrabajador(7, false);
    const req = http.expectOne(`${base}/trabajadores/7/desactivar`);
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toBeNull();
    req.flush({ success: true, message: '', data: { id_trabajador: 7, activo: false } });
    expect((await response).activo).toBe(false);
  });
  it('consulta roles reales', async () => {
    const result = api.roles();
    http.expectOne(`${base}/roles`).flush({ success: true, message: '', data: [{ id_rol: 3, nombre: 'EVALUADOR', descripcion: null }] });
    expect((await result)[0].id_rol).toBe(3);
  });
  it('normaliza campos opcionales sin perder false', () => {
    expect(optionalText('  ')).toBeNull();
    expect(optionalText('  Lima  ')).toBe('Lima');
    expect(boolFilter('false')).toBe(false);
    expect(boolFilter('')).toBeUndefined();
  });
});
