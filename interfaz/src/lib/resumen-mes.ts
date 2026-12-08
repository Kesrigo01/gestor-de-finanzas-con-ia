/**
 * Mes de trabajo («AAAA-MM») de las pantallas con selector de mes. Aritmética de calendario,
 * nunca de importes. La URL manda: un mes no válido se corrige aquí y la API no se llama con él.
 */
import { ZONA } from './formato';

export const ANIO_MIN = 2000;
export const ANIO_MAX = 2100;
export const MES_MIN = `${ANIO_MIN}-01`;
export const MES_MAX = `${ANIO_MAX}-12`;
export const TEXTO_MES_INVALIDO = 'Escriba el mes con formato AAAA-MM y un año entre 2000 y 2100. Ejemplo: 2026-03.';

const FORMA = /^(\d{4})-(0[1-9]|1[0-2])$/;

export function mesValido(texto: string | null | undefined): texto is string {
  const m = FORMA.exec(texto ?? '');
  if (!m) return false;
  const anio = Number(m[1]);
  return anio >= ANIO_MIN && anio <= ANIO_MAX;
}

/** Mes en curso en America/Bogota. */
export function mesActual(ahora: Date = new Date()): string {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA, year: 'numeric', month: '2-digit' }).formatToParts(ahora);
  const v = (t: string) => p.find((x) => x.type === t)?.value ?? '';
  return `${v('year')}-${v('month')}`;
}

/** Suma `n` meses (puede ser negativo) sin validar el rango. */
export function sumarMeses(mes: string, n: number): string {
  const m = FORMA.exec(mes);
  if (!m) throw new TypeError('Mes no válido');
  const total = Number(m[1]) * 12 + (Number(m[2]) - 1) + n;
  return `${String(Math.floor(total / 12)).padStart(4, '0')}-${String((total % 12) + 1).padStart(2, '0')}`;
}

/** Mes para el parámetro `?mes=` de la URL: el válido, o el mes en curso (con `corregido`). */
export function mesDeParametro(valor: string | null, ahora?: Date): { mes: string; corregido: boolean; presente: boolean } {
  if (mesValido(valor)) return { mes: valor, corregido: false, presente: true };
  return { mes: mesActual(ahora), corregido: valor !== null, presente: valor !== null };
}

/** Primer mes de la ventana de 12 meses que termina en `mes` (sin bajar de 2000-01). */
export function desdeDoceMeses(mes: string): string {
  const d = sumarMeses(mes, -11);
  return mesValido(d) ? d : MES_MIN;
}

export function puedeMover(mes: string, n: number): boolean {
  return mesValido(sumarMeses(mes, n));
}
