import type { Parametros } from '@/api/cliente';
import type { TipoMovimiento } from '@/lib/tipos-api';

export interface Filtros {
  desde: string;
  hasta: string;
  cuenta_id: string;
  categoria_id: string;
  tipo: '' | TipoMovimiento;
  texto: string;
  sin_categoria: boolean;
  con_sugerencia: boolean;
}

export const FILTROS_VACIOS: Filtros = {
  desde: '', hasta: '', cuenta_id: '', categoria_id: '', tipo: '', texto: '', sin_categoria: false, con_sugerencia: false,
};

/** Solo viajan los filtros con valor. */
export function aParametros(f: Filtros): Parametros {
  const p: Parametros = {};
  for (const k of ['desde', 'hasta', 'cuenta_id', 'categoria_id', 'tipo'] as const) {
    if (f[k]) p[k] = f[k];
  }
  const texto = f.texto.trim();
  if (texto) p.texto = texto;
  if (f.sin_categoria) p.sin_categoria = true;
  if (f.con_sugerencia) p.con_sugerencia = true;
  return p;
}

export const hayFiltros = (f: Filtros): boolean => Object.keys(aParametros(f)).length > 0;
