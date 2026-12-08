import { EstadoAutorizacionPipe } from './estado-autorizacion.pipe';
import { FechaLimaPipe } from './fecha-lima.pipe';

describe('Presentación clínica', () => {
  it('humanizes without changing API values', () => {
    const pipe = new EstadoAutorizacionPipe();
    expect(pipe.transform('NO_AUTORIZADO')).toBe('No autorizado');
    expect(pipe.transform('AUTORIZADO')).toBe('Autorizado');
  });
  it('formats local timestamps without shifting time', () => {
    const pipe = new FechaLimaPipe();
    expect(pipe.transform('2026-12-31T12:00:00')).toBe('31/12/2026 12:00');
    expect(pipe.transform(null)).toBe('Sin vencimiento');
  });
});
