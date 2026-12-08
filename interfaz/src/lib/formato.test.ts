import { describe, expect, it } from 'vitest';
import {
  comoDinero, formatearCOP, formatearFecha, formatearFechaHora, formatearFraccionComoPorcentaje,
  formatearMes, formatearNumero, formatearPorcentaje,
} from './formato';

const N = '\u00a0';

describe('formatearCOP', () => {
  it('agrupa miles y usa coma decimal', () => {
    expect(formatearCOP('1234567.8')).toBe(`$${N}1.234.567,80`);
    expect(formatearCOP('0')).toBe(`$${N}0,00`);
  });
  it('conserva 16 cifras enteras sin perder precisión', () => {
    expect(formatearCOP('9007199254740993.07')).toBe(`$${N}9.007.199.254.740.993,07`);
    expect(formatearCOP('12345678901234567890.99', 2)).toBe(`$${N}12.345.678.901.234.567.890,99`);
  });
  it('maneja negativos y no muestra -0', () => {
    expect(formatearCOP('-1500.5')).toBe(`-$${N}1.500,50`);
    expect(formatearCOP('-0.001')).toBe(`$${N}0,00`);
  });
  it('redondea mitad hacia afuera de cero sobre los dígitos', () => {
    expect(formatearCOP('0.005')).toBe(`$${N}0,01`);
    expect(formatearCOP('0.004999')).toBe(`$${N}0,00`);
    expect(formatearCOP('999.995')).toBe(`$${N}1.000,00`);
    expect(formatearCOP('-2.675')).toBe(`-$${N}2,68`);
    expect(formatearCOP('1234.5', 0)).toBe(`$${N}1.235`);
    expect(formatearCOP('99999999999999999.5', 0)).toBe(`$${N}100.000.000.000.000.000`);
  });
  it('rechaza cadenas que no son decimales', () => {
    for (const malo of ['', '1e3', '1,5', ' 1', '1.', '.5', 'NaN', '--1']) {
      expect(() => formatearCOP(malo)).toThrow();
      expect(() => comoDinero(malo)).toThrow();
    }
  });
});

describe('números y porcentajes', () => {
  it('formatea números es-CO', () => {
    expect(formatearNumero('1234.5')).toBe('1.234,5');
    expect(formatearNumero('0007')).toBe('7');
  });
  it('porcentaje a partir de la cadena', () => {
    expect(formatearPorcentaje('12.54')).toBe(`12,5${N}%`);
    expect(formatearPorcentaje('100', 0)).toBe(`100${N}%`);
  });
  it('fracción a porcentaje sin multiplicar en coma flotante', () => {
    expect(formatearFraccionComoPorcentaje('0.873')).toBe(`87${N}%`);
    expect(formatearFraccionComoPorcentaje('0.875', 1)).toBe(`87,5${N}%`);
    expect(formatearFraccionComoPorcentaje('1')).toBe(`100${N}%`);
    expect(formatearFraccionComoPorcentaje('0.07', 0)).toBe(`7${N}%`);
    expect(formatearFraccionComoPorcentaje('0.1234', 2)).toBe(`12,34${N}%`);
  });
});

describe('fechas', () => {
  it('fecha de calendario sin desfase de zona', () => {
    expect(formatearFecha('2026-12-03')).toBe('3 dic 2026');
    expect(formatearFecha('2028-02-29', true)).toBe('29 de febrero de 2028');
  });
  it('rechaza fechas inexistentes o mal formadas', () => {
    expect(() => formatearFecha('2027-02-29')).toThrow();
    expect(() => formatearFecha('2026-13-01')).toThrow();
    expect(() => formatearFecha('3/12/2026')).toThrow();
  });
  it('mes', () => {
    expect(formatearMes('2026-12')).toBe('diciembre de 2026');
    expect(() => formatearMes('2026-00')).toThrow();
  });
  it('instante en America/Bogota (UTC-5)', () => {
    expect(formatearFechaHora('2026-12-04T01:05:00Z')).toBe(`3 dic 2026, 8:05${N}p.${N}m.`);
    expect(formatearFechaHora('2026-12-03T05:00:00Z')).toBe(`3 dic 2026, 12:00${N}a.${N}m.`);
    expect(formatearFechaHora('2026-12-03T17:30:00Z')).toBe(`3 dic 2026, 12:30${N}p.${N}m.`);
    expect(() => formatearFechaHora('no es fecha')).toThrow();
  });
});
