import { describe, expect, it } from 'vitest';
import { civilDate, civilString, numberValue, numberString } from './civil-form';

describe('adaptadores de formularios', () => {
  it('conserva fecha civil y segundos sin convertir a UTC', () => {
    expect(civilString(civilDate('2026-12-08T12:15:32'), true)).toBe('2026-12-08T12:15:32');
    expect(civilString(civilDate('1998-08-22'), false)).toBe('1998-08-22');
    expect(civilDate('2026-02-30')).toBeNull();
  });
  it('conserva ausencia y decimales sin sustituirlos por cero', () => {
    expect(numberValue('')).toBeNull();
    expect(numberString(null)).toBe('');
    expect(numberString(numberValue('75.25'))).toBe('75.25');
    expect(numberString(0)).toBe('0');
  });
});
