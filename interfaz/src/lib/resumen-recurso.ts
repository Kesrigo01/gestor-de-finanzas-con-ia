import { useRecurso } from './recurso';

export interface Vista<T> {
  /** Datos vigentes: solo los del mes pedido (nunca los del mes anterior mientras carga el nuevo). */
  datos: T | null;
  cargando: boolean;
  error: unknown;
  hayError: boolean;
  reintentar: () => void;
}

/**
 * Como `useRecurso`, pero descarta como datos los de otra clave: al cambiar de mes la vista pasa a
 * «cargando» en vez de mostrar el mes anterior bajo el título del nuevo. En un reintento del mismo
 * mes conserva el contenido previo (ocupado).
 */
export function useVista<T>(clave: string, carga: () => Promise<T>, esVigente: (d: T) => boolean): Vista<T> {
  const r = useRecurso<T>(clave, carga);
  const datos = r.datos !== null && esVigente(r.datos) ? r.datos : null;
  return { datos, cargando: r.estado === 'cargando', error: r.error, hayError: r.estado === 'error', reintentar: r.reintentar };
}
