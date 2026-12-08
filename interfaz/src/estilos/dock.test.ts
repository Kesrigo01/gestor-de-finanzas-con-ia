import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

/**
 * El dock móvil flota sobre tarjetas: su fondo debe ser opaco (sin vidrio ni desenfoque) y sus
 * iconos legibles. Mide las 8 combinaciones tema x paleta a partir de corbel.css.
 */
const css = readFileSync(resolve(process.cwd(), 'src/estilos/corbel.css'), 'utf8');

interface Bloque { dark: boolean; pal: string | null; vars: Record<string, string> }
const bloques: Bloque[] = [];
for (const m of css.matchAll(/(:root(?:\[[^\]]+\])*)\{([^}]*)\}/g)) {
  const sel = m[1] ?? '';
  const vars: Record<string, string> = {};
  for (const d of (m[2] ?? '').matchAll(/(--cb-[\w-]+):([^;]+);/g)) vars[d[1] ?? ''] = (d[2] ?? '').trim();
  bloques.push({ dark: /data-theme="dark"/.test(sel), pal: /data-palette="(\w+)"/.exec(sel)?.[1] ?? null, vars });
}
function tokens(dark: boolean, pal: string): Record<string, string> {
  const rango = (b: Bloque) => (b.pal ? 2 : 0) + (b.dark ? 1 : 0) + (b.pal && b.dark ? 1 : 0);
  const t: Record<string, string> = {};
  for (const b of bloques.filter((x) => (!x.pal || x.pal === pal) && (!x.dark || dark)).sort((a, b) => rango(a) - rango(b))) Object.assign(t, b.vars);
  return t;
}
type RGBA = [number, number, number, number];
function color(v: string): RGBA {
  const hex = /^#([0-9a-f]{6})$/i.exec(v);
  if (hex?.[1]) return [0, 2, 4].map((i) => parseInt((hex[1] ?? '').slice(i, i + 2), 16)).concat(1) as RGBA;
  const rgba = /^rgba?\(([^)]+)\)$/.exec(v);
  if (rgba?.[1]) { const p = rgba[1].split(',').map(Number); return [p[0] ?? 0, p[1] ?? 0, p[2] ?? 0, p[3] ?? 1]; }
  throw new Error(`color no soportado: ${v}`);
}
const sobre = (fg: RGBA, bg: RGBA): RGBA => [0, 1, 2].map((i) => (fg[i] ?? 0) * fg[3] + (bg[i] ?? 0) * (1 - fg[3])).concat(1) as RGBA;
const lum = ([r, g, b]: RGBA) => {
  const f = (c: number) => ((c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
};
const ratio = (a: RGBA, b: RGBA) => { const [x = 0, y = 0] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

const COMBOS = ['mono', 'pastel', 'ocean', 'sage'].flatMap((pal) => [false, true].map((dark) => ({ pal, dark })));

describe.each(COMBOS)('dock móvil · $pal · oscuro=$dark', ({ pal, dark }) => {
  const t = tokens(dark, pal);
  const dock = color(t['--cb-dock'] ?? '');
  const sobreDock = color(t['--cb-on-dock'] ?? '');

  it('el fondo es opaco: nada de la tarjeta de debajo se transparenta', () => {
    expect(dock[3]).toBe(1);
  });
  it('icono inactivo (opacidad .74) 4,5:1 como mínimo y activo aún más, sobre el dock', () => {
    const inactivo = sobre([sobreDock[0], sobreDock[1], sobreDock[2], 0.74], dock);
    expect(ratio(inactivo, dock)).toBeGreaterThanOrEqual(4.5);
    const hover = sobre([255, 255, 255, 0.13], dock);
    expect(ratio(sobreDock, hover)).toBeGreaterThanOrEqual(4.5);
  });
  it('el punto de página activa se distingue (3:1) del dock', () => {
    const punto = pal === 'mono' && !dark ? ([255, 255, 255, 1] as RGBA) : color(t['--cb-mint'] ?? '');
    expect(ratio(punto, dock)).toBeGreaterThanOrEqual(3);
  });
  it('el dock no se funde con una tarjeta clara u oscura detrás: distinto de la superficie', () => {
    const tarjeta = color(t['--cb-float'] ?? t['--cb-surface'] ?? '');
    expect(ratio(dock, tarjeta)).toBeGreaterThan(1.1);
  });
});
