import type { CategoriaAprobada, Fila, Naturaleza, TextoAprobado } from '@/lib/tipos-api';

/** Fila de la previa cuyo texto saneado saldría hacia la IA. */
export interface FilaIA {
  numero: number;
  texto: string;
  naturaleza: Naturaleza;
}

/** Las filas con texto para la IA: solo gastos e ingresos; el servidor ya lo saneó. */
export function filasParaIA(filas: Fila[]): FilaIA[] {
  return filas.flatMap((f) => (f.texto_ia && (f.tipo === 'gasto' || f.tipo === 'ingreso') ? [{ numero: f.numero, texto: f.texto_ia, naturaleza: f.tipo }] : []));
}

const clave = (f: { naturaleza: string; texto: string }) => JSON.stringify([f.naturaleza, f.texto]);

/**
 * Un texto se aprueba solo si TODAS las filas con ese texto y naturaleza siguen marcadas: la
 * identidad de un texto es naturaleza + texto. Devuelve exactamente lo que viajaría al confirmar.
 */
export function textosAprobados(filas: FilaIA[], marcadas: ReadonlySet<number>): TextoAprobado[] {
  const por = new Map<string, { ok: boolean; t: TextoAprobado }>();
  for (const f of filas) {
    const k = clave(f);
    const previo = por.get(k);
    const ok = (previo?.ok ?? true) && marcadas.has(f.numero);
    por.set(k, { ok, t: { texto: f.texto, naturaleza: f.naturaleza } });
  }
  return [...por.values()].filter((x) => x.ok).map((x) => x.t);
}

/** Cuerpo de aprobación de la confirmación: sin textos aprobados no se aprueba ninguna categoría. */
export function aprobacionDeImportacion(filas: FilaIA[], marcadas: ReadonlySet<number>, categorias: CategoriaAprobada[]) {
  const textos = textosAprobados(filas, marcadas);
  return { textos_ia: textos, categorias_ia: textos.length ? categorias.map((c) => ({ nombre: c.nombre, naturaleza: c.naturaleza })) : [] };
}
