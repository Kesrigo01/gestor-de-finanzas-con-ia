import { describe, expect, it } from 'vitest';
import { desdeDoceMeses, mesActual, mesDeParametro, mesValido, puedeMover, sumarMeses } from './resumen-mes';
import { copExacto } from './resumen-formato';

describe('mes de trabajo', () => {
  it('valida AAAA-MM con año entre 2000 y 2100', () => {
    for (const ok of ['2000-01', '2026-03', '2100-12']) expect(mesValido(ok)).toBe(true);
    for (const mal of ['1999-12', '2101-01', '2026-13', '2026-00', '2026-3', '26-03', '', null, undefined, '2026-03-01', '9999-12']) expect(mesValido(mal)).toBe(false);
  });
  it('suma meses cruzando años, también hacia atrás', () => {
    expect(sumarMeses('2026-12', 1)).toBe('2027-01');
    expect(sumarMeses('2026-01', -1)).toBe('2025-12');
    expect(sumarMeses('2026-03', -11)).toBe('2025-04');
    expect(sumarMeses('2026-03', 24)).toBe('2028-03');
  });
  it('el mes en curso sale de Bogotá', () => {
    expect(mesActual(new Date('2026-12-01T03:00:00Z'))).toBe('2026-11'); // 22:00 del 30 en Bogotá
    expect(mesActual(new Date('2026-12-01T05:00:00Z'))).toBe('2026-12'); // 00:00 del 1
  });
  it('un parámetro no válido se corrige al mes en curso y lo declara', () => {
    expect(mesDeParametro('2026-03')).toEqual({ mes: '2026-03', corregido: false, presente: true });
    const ahora = new Date('2026-12-03T15:00:00Z');
    expect(mesDeParametro('9999-12', ahora)).toEqual({ mes: '2026-12', corregido: true, presente: true });
    expect(mesDeParametro(null, ahora)).toEqual({ mes: '2026-12', corregido: false, presente: false });
  });
  it('la ventana de 12 meses no baja de 2000-01 y los extremos no se cruzan', () => {
    expect(desdeDoceMeses('2026-03')).toBe('2025-04');
    expect(desdeDoceMeses('2000-06')).toBe('2000-01');
    expect(puedeMover('2000-01', -1)).toBe(false);
    expect(puedeMover('2100-12', 1)).toBe(false);
    expect(puedeMover('2026-03', 1)).toBe(true);
  });
});

describe('copExacto', () => {
  const N = ' ';
  it('sin decimales si son .00 y con centavos si no; nunca redondea', () => {
    expect(copExacto('3000000.00')).toBe(`$${N}3.000.000`);
    expect(copExacto('8500.50')).toBe(`$${N}8.500,50`);
    expect(copExacto('-75470.50')).toBe(`-$${N}75.470,50`);
    expect(copExacto('9999999999999999.99')).toBe(`$${N}9.999.999.999.999.999,99`);
    expect(copExacto('0.01')).toBe(`$${N}0,01`);
  });
});
