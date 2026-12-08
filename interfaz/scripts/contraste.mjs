// Mide el contraste WCAG de las 8 combinaciones tema x paleta a partir de src/estilos/corbel.css.
// Uso: node scripts/contraste.mjs   (sale con código 1 si algún par obligatorio no llega al mínimo)
import { readFileSync } from 'node:fs';

const css = readFileSync(new URL('../src/estilos/corbel.css', import.meta.url), 'utf8');
const bloques = [];
const re = /(:root(?:\[[^\]]+\])*(?::not\([^)]*\))?)\{([^}]*)\}/g;
for (let m; (m = re.exec(css)); ) {
  const sel = m[1];
  if (sel.includes(':not')) continue;
  const dark = /data-theme="dark"/.test(sel);
  const pal = /data-palette="(\w+)"/.exec(sel)?.[1] ?? null;
  const vars = {};
  for (const d of m[2].matchAll(/(--cb-[\w-]+):([^;]+);/g)) vars[d[1]] = d[2].trim();
  bloques.push({ dark, pal, vars });
}

function tokens(dark, pal) {
  const t = {};
  // orden de cascada = orden del archivo con especificidad creciente
  for (const orden of [(b) => !b.dark && !b.pal, (b) => b.dark && !b.pal, (b) => !b.dark && b.pal === pal, (b) => b.dark && b.pal === pal]) {
    if (orden === undefined) continue;
  }
  const aplicables = bloques.filter((b) => (!b.pal || b.pal === pal) && (!b.dark || dark));
  const rango = (b) => (b.pal ? 2 : 0) + (b.dark ? 1 : 0) + (b.pal && b.dark ? 1 : 0);
  aplicables.sort((a, b) => rango(a) - rango(b));
  for (const b of aplicables) Object.assign(t, b.vars);
  return t;
}

function color(v) {
  v = v.trim();
  let m = /^#([0-9a-f]{6})$/i.exec(v);
  if (m) return [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16)).concat(1);
  m = /^#([0-9a-f]{3})$/i.exec(v);
  if (m) return [0, 1, 2].map((i) => parseInt(m[1][i] + m[1][i], 16)).concat(1);
  m = /^rgba?\(([^)]+)\)$/.exec(v);
  if (m) {
    const p = m[1].split(',').map(Number);
    return [p[0], p[1], p[2], p[3] ?? 1];
  }
  throw new Error('color no soportado: ' + v);
}
const sobre = (fg, bg) => [0, 1, 2].map((i) => fg[i] * fg[3] + bg[i] * (1 - fg[3])).concat(1);
const lum = ([r, g, b]) => {
  const f = (c) => ((c /= 255) <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
};
const ratio = (a, b) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

const filas = [];
let fallos = 0;
const TONOS = ['sky', 'mint', 'lemon', 'coral'];

for (const pal of ['mono', 'pastel', 'ocean', 'sage']) {
  for (const dark of [false, true]) {
    const t = tokens(dark, pal);
    const c = (n) => color(t[`--cb-${n}`]);
    const bg = c('bg');
    const comb = `${pal}/${dark ? 'oscuro' : 'claro'}`;
    // fondos posibles detrás del vidrio: el fondo liso y cada mancha de la malla
    const fondos = [['fondo', bg], ...['a', 'b', 'c'].map((k) => [`malla-${k}`, sobre(c(`mesh-${k}`), bg)])];
    const prueba = (nombre, fg, fondo, min) => {
      const f = sobre(fg, fondo);
      const r = ratio(f, fondo);
      const ok = r >= min;
      if (!ok) fallos++;
      filas.push({ comb, nombre, ratio: Number(r.toFixed(2)), min, ok });
    };
    for (const [nf, fb] of fondos) {
      const glass = sobre(c('glass'), fb);
      for (const k of ['text', 'muted', 'faint']) {
        prueba(`${k} sobre ${nf}`, c(k), fb, 4.5);
        prueba(`${k} sobre vidrio/${nf}`, c(k), glass, 4.5);
      }
      prueba(`delta sube sobre vidrio/${nf}`, c('up'), sobre(c('up-soft'), glass), 4.5);
      prueba(`delta baja sobre vidrio/${nf}`, c('down'), sobre(c('down-soft'), glass), 4.5);
      prueba(`aviso sobre vidrio/${nf}`, c('warn'), sobre(c('warn-soft'), glass), 4.5);
      prueba(`etiqueta mar sobre vidrio/${nf}`, c('sea'), sobre(c('sea-soft'), glass), 4.5);
      prueba(`activo sobre vidrio/${nf}`, c('primary-ink'), sobre(c('primary-soft'), glass), 4.5);
      prueba(`borde de control sobre vidrio/${nf}`, c('ctl'), glass, 3);
      prueba(`anillo (primary) sobre vidrio/${nf}`, c('primary'), glass, 3);
      prueba(`serie c1 sobre vidrio/${nf}`, c('c1'), glass, 3);
      for (let i = 1; i <= 5; i++) prueba(`serie dona s${i} sobre vidrio/${nf}`, c(`s${i}`), glass, 3);
      
      prueba(`calor 4 sobre vidrio/${nf}`, c('heat-4'), glass, 3);
    }
    for (let l = 0; l <= 4; l++) prueba(`número del día sobre calor ${l}`, c(`hi${l}`), c(`heat-${l}`), 4.5);
    const flot = c('float');
    for (const k of ['text', 'muted', 'faint']) prueba(`${k} sobre flotante`, c(k), flot, 4.5);
    prueba('borde de control sobre flotante', c('ctl'), flot, 3);
    prueba('texto sobre píldora', c('on-pill'), c('pill'), 4.5);
    prueba('texto sobre dock', c('on-dock'), sobre(c('dock'), bg), 4.5);
    prueba('texto 70 % sobre píldora (tooltip)', [...sobre([...c('on-pill').slice(0, 3), 0.7], c('pill')).slice(0, 3), 1], c('pill'), 4.5);
    // baldosas de color: texto fijo #14202a con tintas rgba
    const cb = c('coral');
    prueba('insignia sobre coral', color('#14202a'), cb, 4.5);
    prueba('texto sobre menta (en vivo)', color('#14202a'), c('mint'), 4.5);
    for (const tono of TONOS) {
      let bt = c(tono);
      const claro = !(pal === 'mono' && !dark && tono === 'sky');
      if (claro) {
        prueba(`baldosa ${tono}: texto`, color('#14202a'), bt, 4.5);
        prueba(`baldosa ${tono}: atenuado`, color('rgba(20,32,42,.84)'), bt, 4.5);
        prueba(`baldosa ${tono}: tenue`, color('rgba(20,32,42,.8)'), bt, 4.5);
        prueba(`baldosa ${tono}: sube`, color('#1b5e4a'), sobre(color('rgba(255,255,255,.55)'), bt), 4.5);
        prueba(`baldosa ${tono}: baja`, color('#8f3220'), sobre(color('rgba(255,255,255,.55)'), bt), 4.5);
      } else {
        prueba(`baldosa ${tono}: texto`, color('#f3f7f8'), bt, 4.5);
        prueba(`baldosa ${tono}: atenuado`, color('rgba(243,247,248,.86)'), bt, 4.5);
        prueba(`baldosa ${tono}: tenue`, color('rgba(243,247,248,.8)'), bt, 4.5);
      }
    }
    const oc = c('ocean');
    prueba('océano: texto', color('#f3f7f8'), oc, 4.5);
    prueba('océano: atenuado', color('rgba(243,247,248,.86)'), oc, 4.5);
    prueba('océano: tenue', color('rgba(243,247,248,.8)'), oc, 4.5);
    prueba('océano: sube', color('#8fe3c4'), oc, 4.5);
    prueba('océano: baja', color('#ffb3a1'), oc, 4.5);
    prueba('océano: serie c1', c('oc-1'), oc, 3);
    prueba('océano: serie c2', c('oc-2'), oc, 3);
    prueba('océano: serie c4', c('oc-3'), oc, 3);
    prueba('océano: arco sobre pista', color('#f3f7f8'), oc, 3);
  }
}

const malos = filas.filter((f) => !f.ok);
const peor = {};
for (const f of filas) if (!peor[f.comb] || f.ratio / f.min < peor[f.comb].ratio / peor[f.comb].min) peor[f.comb] = f;
console.log(`Pares medidos: ${filas.length}; fallos: ${malos.length}`);
const unicos = new Map();
for (const m of malos) {
  const k = `${m.comb} | ${m.nombre}`;
  unicos.set(k, `${m.ratio} < ${m.min}`);
}
for (const [k, v] of unicos) console.log('FALLA', k, v);
for (const [k, f] of Object.entries(peor)) console.log('margen mínimo', k, '|', f.nombre, f.ratio, '(mín.', f.min + ')');
process.exit(fallos ? 1 : 0);
