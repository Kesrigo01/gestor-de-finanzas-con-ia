import { formatearCOP } from './formato';

/**
 * Importe del servidor tal cual: sin decimales si son «.00»; con centavos si no (nunca redondea
 * un valor con centavos). Opera sobre la cadena decimal.
 */
export function copExacto(valor: string): string {
  return valor.endsWith('.00') ? formatearCOP(valor, 0) : formatearCOP(valor, 2);
}
