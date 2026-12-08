import { describe, expect, it } from 'vitest';
import { esCero, esNegativo, fechaSegura, IMPORTE_RE, importeMovimiento, plural } from './texto';

describe('texto', () => {
  it('plural', () => {
    expect(plural(1, 'movimiento', 'movimientos')).toBe('1 movimiento');
    expect(plural(0, 'movimiento', 'movimientos')).toBe('0 movimientos');
    expect(plural(2, 'texto', 'textos')).toBe('2 textos');
  });
  it('importe escrito por la persona', () => {
    for (const ok of ['-45000.50', '12', '-0.5', '1234567890123456.99']) expect(IMPORTE_RE.test(ok), ok).toBe(true);
    for (const mal of ['', '-45.000,50', '1,5', '12345678901234567', '1.234', 'abc', '--1', '1e5', ' 1']) expect(IMPORTE_RE.test(mal), mal).toBe(false);
  });
  it('cero y signo se deciden sobre el texto', () => {
    expect(esCero('0.00')).toBe(true);
    expect(esCero('-0')).toBe(true);
    expect(esCero('0.01')).toBe(false);
    expect(esNegativo('-0.00')).toBe(false);
    expect(esNegativo('-5.00')).toBe(true);
    expect(esNegativo('5.00')).toBe(false);
  });
  it('importes de 16 cifras con centavos sin pasar por flotante', () => {
    expect(importeMovimiento('-1234567890123456.78')).toBe('-$ 1.234.567.890.123.456,78');
    expect(importeMovimiento('45000.00')).toBe('$ 45.000');
    expect(importeMovimiento('-8500.50')).toBe('-$ 8.500,50');
  });
  it('fecha rara se muestra tal cual', () => {
    expect(fechaSegura('2026-03-01')).toBe('1 mar 2026');
    expect(fechaSegura('no es fecha')).toBe('no es fecha');
  });
});
