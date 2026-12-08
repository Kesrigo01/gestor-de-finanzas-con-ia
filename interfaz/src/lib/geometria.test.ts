import { describe, expect, it } from 'vitest';
import {
  aNumero, enteroATexto, escala, etiquetaEje, fraccionMini, posY, puntosLinea, segmentos, tramo, trazo,
} from './geometria';

describe('escala', () => {
  it('sin datos o todo cero: 0–1 sin NaN', () => {
    expect(escala([])).toMatchObject({ min: 0, max: 1 });
    expect(escala([0, 0])).toMatchObject({ min: 0, max: 1 });
  });
  it('solo positivos: parte de cero con 5 marcas redondas', () => {
    const e = escala([120000, 2300000]);
    expect(e.min).toBe(0);
    expect(e.marcas).toHaveLength(5);
    expect(e.max).toBeGreaterThanOrEqual(2300000);
    expect(e.marcas.at(-1)).toBe(0);
  });
  it('con negativos el cero cae sobre una marca', () => {
    const e = escala([-300000, 800000]);
    expect(e.min).toBeLessThan(0);
    expect(e.marcas).toContain(0);
    expect(e.max).toBeGreaterThanOrEqual(800000);
    expect(e.min).toBeLessThanOrEqual(-300000);
  });
  it('todo negativo', () => {
    const e = escala([-50, -10]);
    expect(e.max).toBeGreaterThanOrEqual(0);
    expect(e.min).toBeLessThanOrEqual(-50);
    expect(e.marcas).toContain(0);
  });
  it('valores iguales no dividen por cero', () => {
    const e = escala([5, 5, 5]);
    expect(e.max).toBeGreaterThanOrEqual(5);
    expect(Number.isFinite(posY(5, e))).toBe(true);
  });
  it('ignora no finitos', () => {
    expect(escala([Number.NaN, Infinity, 10]).max).toBeGreaterThanOrEqual(10);
  });
});

describe('posiciones', () => {
  it('posY limita a 0–100 y tolera rango nulo', () => {
    expect(posY(10, { min: 0, max: 10 })).toBe(0);
    expect(posY(0, { min: 0, max: 10 })).toBe(100);
    expect(posY(99, { min: 0, max: 10 })).toBe(0);
    expect(posY(1, { min: 5, max: 5 })).toBe(100);
  });
  it('tramo: barra desde el cero hacia arriba o abajo', () => {
    const e = { min: -10, max: 10 };
    expect(tramo(5, e)).toEqual({ top: 25, alto: 25 });
    expect(tramo(-5, e)).toEqual({ top: 50, alto: 25 });
    expect(tramo(0, e).alto).toBe(0);
  });
});

describe('etiquetas y números', () => {
  const N = '\u00a0';
  it('etiquetaEje', () => {
    expect(etiquetaEje(0)).toBe(`$${N}0`);
    expect(etiquetaEje(2500000)).toBe(`$${N}2,5${N}M`);
    expect(etiquetaEje(800000)).toBe(`$${N}800${N}mil`);
    expect(etiquetaEje(-1500000)).toBe(`-$${N}1,5${N}M`);
    expect(etiquetaEje(3e9)).toBe(`$${N}3${N}mil${N}M`);
    expect(etiquetaEje(250)).toBe(`$${N}250`);
  });
  it('enteroATexto evita notación científica', () => {
    expect(enteroATexto(1e21)).toBe('1000000000000000000000');
    expect(enteroATexto(Number.NaN)).toBe('0');
    expect(enteroATexto(-12.4)).toBe('-12');
  });
  it('aNumero tolera nulos y basura', () => {
    expect(aNumero(null)).toBe(0);
    expect(aNumero('abc')).toBe(0);
    expect(aNumero('12.5')).toBe(12.5);
  });
});

describe('dibujo', () => {
  it('segmentos normalizan y toleran ceros', () => {
    const s = segmentos([50, 25, 25]);
    expect(s.map((x) => x.largo)).toEqual([50, 25, 25]);
    expect(s[2]?.inicio).toBe(75);
    expect(segmentos([0, 0]).every((x) => x.largo === 0)).toBe(true);
    expect(segmentos([-5, 10])[0]?.largo).toBe(0);
  });
  it('puntosLinea: vacío, uno y planos', () => {
    expect(puntosLinea([], 84, 40)).toEqual([]);
    expect(puntosLinea([3], 84, 40)).toEqual([[4, 20]]);
    const plano = puntosLinea([2, 2, 2], 84, 40);
    expect(plano.every(([, y]) => y === 20)).toBe(true);
    const p = puntosLinea([-1, 0, 5], 84, 40);
    expect(p.every(([x, y]) => Number.isFinite(x) && Number.isFinite(y))).toBe(true);
    expect(trazo(p).startsWith('M')).toBe(true);
  });
  it('fraccionMini', () => {
    expect(fraccionMini(5, 0)).toBe(0);
    expect(fraccionMini(5, 10)).toBe(0.5);
    expect(fraccionMini(-5, 10)).toBe(0);
    expect(fraccionMini(50, 10)).toBe(1);
  });
});
