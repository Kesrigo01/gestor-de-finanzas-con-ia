import { plural } from '@/lib/texto';
import type { Clasificacion } from '@/lib/tipos-api';

const IA_RESULTADOS: Record<string, string> = {
  usada: 'La IA clasificó los textos enviados.',
  cache: 'Se usaron respuestas guardadas, sin envío.',
  tope_agotado: 'Se alcanzó el tope mensual de la IA.',
  no_disponible: 'La IA no respondió; lo pendiente quedó sin categoría.',
  respuesta_invalida: 'La IA devolvió una respuesta no utilizable; lo pendiente quedó sin categoría.',
};

const num = (v: unknown): number => (typeof v === 'number' && Number.isFinite(v) ? v : 0);

/** Lee X-Clasificacion con cuidado: es una cabecera de texto, no un tipo garantizado. */
export function leerClasificacion(cabecera: string | null): Clasificacion | null {
  if (!cabecera) return null;
  try {
    const o: unknown = JSON.parse(cabecera);
    if (typeof o !== 'object' || o === null) return null;
    const c = o as Record<string, unknown>;
    return {
      por_regla: num(c.por_regla), por_cache: num(c.por_cache), por_ia: num(c.por_ia), sugeridas: num(c.sugeridas),
      sin_categoria: num(c.sin_categoria), ia_estado: typeof c.ia_estado === 'string' ? c.ia_estado : null,
      textos_omitidos: num(c.textos_omitidos),
    };
  } catch {
    return null;
  }
}

export function textoClasificacion(c: Clasificacion | null): string {
  if (!c) return 'No se pudo clasificar automáticamente; puede hacerlo desde «Clasificación».';
  const partes = [
    `Clasificación automática: ${plural(c.por_regla, 'por regla', 'por reglas')}, ${plural(c.por_cache, 'por respuesta guardada', 'por respuestas guardadas')}, ${plural(c.por_ia, 'por IA', 'por IA')}, ${plural(c.sugeridas, 'sugerido', 'sugeridos')} y ${plural(c.sin_categoria, 'sin categoría', 'sin categoría')}.`,
  ];
  const ia = c.ia_estado ? IA_RESULTADOS[c.ia_estado] : undefined;
  if (ia) partes.push(ia);
  if (c.textos_omitidos) partes.push(`${plural(c.textos_omitidos, 'texto no se envió', 'textos no se enviaron')} a la IA por no estar aprobados.`);
  return partes.join(' ');
}
