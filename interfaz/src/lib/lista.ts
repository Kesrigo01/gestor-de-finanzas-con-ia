import { obtener, type Parametros } from '@/api/cliente';
import type { Pagina } from './tipos-api';

/** Recorre todas las páginas de una lista con cursor (200 por petición). */
export async function todas<T>(ruta: string, params: Parametros = {}): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | null = null;
  do {
    const p: Pagina<T> = await obtener<Pagina<T>>(ruta, { ...params, limite: 200, cursor });
    items.push(...p.items);
    cursor = p.siguiente ?? null;
  } while (cursor);
  return items;
}
