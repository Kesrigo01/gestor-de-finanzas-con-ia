/**
 * Dibujo: escalas, ejes y trazos. Único lugar donde una cadena decimal pasa a número,
 * y solo para posiciones y animación; el texto visible sale siempre de la cadena del servidor.
 */

export function aNumero(valor: string | null | undefined): number {
  if (valor === null || valor === undefined) return 0;
  const n = Number(valor);
  return Number.isFinite(n) ? n : 0;
}

export const limitar = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n));

export interface Escala {
  min: number;
  max: number;
  /** Marcas de arriba (max) a abajo (min), 5 en total. */
  marcas: number[];
}

/** Paso «redondo» (1, 2, 2,5, 5, 10 × 10^k) para dividir un rango en `partes`. */
function pasoRedondo(rango: number, partes: number): number {
  const crudo = rango / partes;
  const exp = 10 ** Math.floor(Math.log10(crudo));
  const f = crudo / exp;
  const base = f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10;
  return base * exp;
}

/**
 * Escala con 5 marcas (4 intervalos). Sin datos o todo cero: 0–1. Con negativos, el cero
 * cae sobre una marca (la escala es simétrica en pasos). Nunca divide por cero.
 */
export function escala(valores: readonly number[]): Escala {
  const finitos = valores.filter(Number.isFinite);
  const hi = Math.max(0, ...finitos);
  const lo = Math.min(0, ...finitos);
  if (hi === 0 && lo === 0) return { min: 0, max: 1, marcas: [1, 0.75, 0.5, 0.25, 0] };
  if (lo === 0) {
    const paso = pasoRedondo(hi, 4);
    const max = paso * Math.ceil(hi / paso / 4) * 4;
    return { min: 0, max, marcas: [0, 1, 2, 3, 4].map((i) => max - (i * max) / 4) };
  }
  // divergente: el cero es una marca; se reparte en pasos iguales hacia arriba y hacia abajo
  const paso = pasoRedondo(hi - lo, 4);
  const arriba = Math.max(0, Math.ceil(hi / paso));
  const abajo = Math.max(1, Math.ceil(-lo / paso));
  // se rellenan hasta 4 intervalos si faltan; si sobran, el paso crece por su salto natural
  let a = arriba, b = abajo;
  while (a + b < 4) {
    if (a >= b) b += 1;
    else a += 1;
  }
  const n = a + b;
  const max = a * paso, min = -b * paso;
  const marcas = Array.from({ length: n + 1 }, (_, i) => max - i * paso);
  return { min, max, marcas };
}

/** Posición vertical en % desde arriba (0 = max, 100 = min) de un valor dentro de la escala. */
export function posY(v: number, e: Pick<Escala, 'min' | 'max'>): number {
  const rango = e.max - e.min;
  if (!(rango > 0)) return 100;
  return limitar(((e.max - v) / rango) * 100, 0, 100);
}

/** Tramo de barra entre el cero (o el mínimo) y el valor: top y alto en %. */
export function tramo(v: number, e: Pick<Escala, 'min' | 'max'>): { top: number; alto: number } {
  const cero = posY(0, e);
  const y = posY(v, e);
  return { top: Math.min(cero, y), alto: Math.abs(cero - y) };
}

/** Etiqueta corta de eje es-CO, p. ej. 2500000 -> "$ 2,5 M", 800000 -> "$ 800 mil". Marca de dibujo, no cifra del usuario. */
export function etiquetaEje(n: number): string {
  const NBSP = '\u00a0';
  const abs = Math.abs(n);
  const signo = n < 0 ? '-' : '';
  const coma = (x: number) => String(Math.round(x * 100) / 100).replace('.', ',');
  if (abs < 0.5) return `$${NBSP}0`;
  if (abs >= 1e9) return `${signo}$${NBSP}${coma(abs / 1e9)}${NBSP}mil${NBSP}M`;
  if (abs >= 1e6) return `${signo}$${NBSP}${coma(abs / 1e6)}${NBSP}M`;
  if (abs >= 1e3) return `${signo}$${NBSP}${coma(abs / 1e3)}${NBSP}mil`;
  return `${signo}$${NBSP}${coma(abs)}`;
}

/** Entero a texto decimal sin notación científica (para animar importes). */
export function enteroATexto(n: number): string {
  if (!Number.isFinite(n)) return '0';
  return BigInt(Math.round(n)).toString();
}

export interface Segmento {
  inicio: number;
  largo: number;
}

/** Segmentos de dona en % (0–100) a partir de participaciones; normaliza si no suman 100. */
export function segmentos(partes: readonly number[]): Segmento[] {
  const util = partes.map((p) => (Number.isFinite(p) && p > 0 ? p : 0));
  const total = util.reduce((a, b) => a + b, 0); // reparto de ángulos, no un importe
  if (!(total > 0)) return util.map(() => ({ inicio: 0, largo: 0 }));
  let acc = 0;
  return util.map((p) => {
    const largo = (p / total) * 100;
    const s = { inicio: acc, largo };
    acc += largo;
    return s;
  });
}

/** Puntos de una línea en una caja w×h con margen; guardas para vacío o valores iguales. */
export function puntosLinea(valores: readonly number[], w: number, h: number, margen = 4): Array<[number, number]> {
  if (valores.length === 0) return [];
  const lo = Math.min(...valores), hi = Math.max(...valores);
  const rango = hi - lo;
  const paso = valores.length > 1 ? (w - 2 * margen) / (valores.length - 1) : 0;
  return valores.map((v, i) => [
    margen + i * paso,
    rango > 0 ? h - margen - ((v - lo) / rango) * (h - 2 * margen) : h / 2,
  ]);
}

const r1 = (n: number) => String(Math.round(n * 10) / 10);

export function trazo(puntos: ReadonlyArray<readonly [number, number]>): string {
  return puntos.map(([x, y], i) => `${i ? 'L' : 'M'}${r1(x)} ${r1(y)}`).join(' ');
}

export { r1 as redondear1 };

/** Relleno (0–1) de una barra mini frente al máximo de la serie; sin máximo positivo, 0. */
export function fraccionMini(v: number, max: number): number {
  return max > 0 && Number.isFinite(v) ? limitar(v / max, 0, 1) : 0;
}
