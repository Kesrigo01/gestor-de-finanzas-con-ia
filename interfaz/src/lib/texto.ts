import { formatearCOP, formatearFecha } from './formato';

/** Textos de presentación y comprobaciones de forma sobre cadenas. No hay cálculo de cifras. */

export const plural = (n: number, uno: string, otros: string): string => `${n} ${n === 1 ? uno : otros}`;

/** Importe escrito por la persona: hasta 16 enteros y 2 decimales, con signo opcional. */
export const IMPORTE_RE = /^-?\d{1,16}(\.\d{1,2})?$/;
export const esCero = (cadena: string): boolean => /^-?0+(\.0+)?$/.test(cadena);
export const esNegativo = (cadena: string): boolean => cadena.startsWith('-') && !esCero(cadena);

export const TIPOS_MOVIMIENTO = { gasto: 'Gasto', ingreso: 'Ingreso', transferencia: 'Transferencia' } as const;

/** Importe de un movimiento: sin centavos cuando son «.00». Solo texto; la cifra es la del servidor. */
export const importeMovimiento = (importe: string): string => formatearCOP(importe, importe.endsWith('.00') ? 0 : 2);

/** Fecha ISO de calendario para mostrar; si el servidor mandara algo raro, se muestra tal cual. */
export function fechaSegura(iso: string): string {
  try {
    return formatearFecha(iso);
  } catch {
    return iso;
  }
}

const ENTIDADES: Record<string, string> = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#x27;': "'" };

/** El servidor guarda los textos con el HTML escapado; se muestran como texto (React lo escapa) tras revertir solo esas cinco entidades. */
export const desescapar = (t: string): string => t.replace(/&(?:amp|lt|gt|quot|#x27);/g, (e) => ENTIDADES[e] ?? e);
