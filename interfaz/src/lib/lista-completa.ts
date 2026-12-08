import { obtener, type Parametros } from '@/api/cliente';

interface Pagina<T> {
  items: T[];
  siguiente?: string | null;
}

/** Recorre todas las páginas de un listado con cursor (límite 200 por página). */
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
