import { obtener } from '@/api/cliente';
import { plural } from '@/lib/texto';
import type { CategoriaAprobada, Consumo, ItemPrevia, Pagina, Previa, TextoAprobado, Transaccion } from '@/lib/tipos-api';

export const MAX_PENDIENTES = 500;

/** Identidad de un texto: naturaleza + texto (el mismo texto puede salir como gasto y como ingreso). */
export const claveTexto = (i: { naturaleza: string; texto: string }): string => JSON.stringify([i.naturaleza, i.texto]);

/** Los movimientos pendientes (hasta 500). Con `reclasificar` también los ya clasificados por regla o IA. */
export async function recolectar(reclasificar: boolean, seguir: () => boolean): Promise<{ ids: string[]; truncado: boolean } | null> {
  const ids: string[] = [];
  let cursor: string | null = null;
  do {
    const p: Pagina<Transaccion> = await obtener<Pagina<Transaccion>>('/transacciones', { limite: 200, cursor, sin_categoria: !reclasificar });
    if (!seguir()) return null;
    for (const t of p.items) {
      if (t.tipo === 'transferencia' || t.origen_categoria === 'manual') continue;
      if (!reclasificar && t.categoria_id) continue;
      if (ids.length >= MAX_PENDIENTES) return { ids, truncado: true };
      ids.push(t.id);
    }
    cursor = p.siguiente ?? null;
  } while (cursor);
  return { ids, truncado: false };
}

/** Una previa de envío tal como se mostró. Vive solo en memoria de la pantalla. */
export interface PreviaLocal {
  ids: string[];
  reclasificar: boolean;
  items: ItemPrevia[];
  categorias: CategoriaAprobada[];
  categorias_omitidas: number;
  resueltos_sin_ia: number;
  sin_envio: number;
  ia_estado: Previa['ia_estado'];
  consumo: Consumo;
  truncado: boolean;
  /** Versión de las palabras ocultas con que se creó. */
  version: number;
}

/** El envío es posible solo con IA activa, con textos y con categorías que mostrar. */
export const puedeEnviar = (p: PreviaLocal): boolean =>
  p.ia_estado === null && p.consumo.ia_habilitada && p.consumo.estado === 'activa' && p.items.length > 0 && p.categorias.length > 0;

/** Exactamente lo que viaja: los textos marcados de la lista mostrada y las categorías mostradas. */
export function cuerpoConIA(p: PreviaLocal, marcadas: ReadonlySet<string>): { textos: TextoAprobado[]; categorias: CategoriaAprobada[] } {
  const textos = p.items.filter((i) => marcadas.has(claveTexto(i))).map((i) => ({ texto: i.texto, naturaleza: i.naturaleza }));
  return { textos, categorias: textos.length ? p.categorias.map((c) => ({ nombre: c.nombre, naturaleza: c.naturaleza })) : [] };
}

export const textoBotonIA = (n: number): string => (n ? `Enviar ${plural(n, 'texto marcado', 'textos marcados')} y clasificar` : 'Marque al menos un texto para enviar');
