import { useCallback, useEffect, useRef, type RefObject } from 'react';

/**
 * Foco diferido: tras una acción (guardar, recargar la lista) se pide un selector y, cuando la
 * vista está lista y el elemento existe, se enfoca. Con `alternativo` se cae a otro elemento si el
 * pedido desapareció (p. ej. el movimiento anulado).
 */
export function useFoco(contenedor: RefObject<HTMLElement | null>, listo: boolean) {
  const pendiente = useRef<{ selector: string; alternativo?: string } | null>(null);

  useEffect(() => {
    const p = pendiente.current;
    if (!p || !listo) return;
    const raiz = contenedor.current ?? document;
    const el = raiz.querySelector<HTMLElement>(p.selector) ?? (p.alternativo ? document.querySelector<HTMLElement>(p.alternativo) : null);
    pendiente.current = null; // se intenta una sola vez, con la vista ya lista
    el?.focus();
  });

  return useCallback((selector: string, alternativo?: string) => {
    pendiente.current = alternativo === undefined ? { selector } : { selector, alternativo };
  }, []);
}

/**
 * Al montarse (p. ej. el contenido de una hoja que acaba de abrirse), enfoca el primer elemento
 * que coincida con `selector`. Va en un cuadro de animación porque el <dialog> se abre justo
 * después de montar su contenido y, antes, sus controles no admiten foco.
 */
export function useFocoAlMontar(contenedor: RefObject<HTMLElement | null>, selector: string) {
  useEffect(() => {
    const id = window.requestAnimationFrame(() => contenedor.current?.querySelector<HTMLElement>(selector)?.focus());
    return () => window.cancelAnimationFrame(id);
  }, [contenedor, selector]);
}
