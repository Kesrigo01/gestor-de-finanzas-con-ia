import { createPortal } from 'react-dom';
import { useOutletContext } from 'react-router';
import type { ReactNode } from 'react';

/** Ranura que el marco deja a la derecha del título de la pantalla. */
export interface ContextoMarco {
  ranura: HTMLElement | null;
}

/**
 * Pone su contenido en la misma fila que el título (ranura del marco). Fuera del marco
 * (pruebas de una pantalla suelta) se dibuja en su sitio.
 */
export function EnTitulo({ children }: { children: ReactNode }) {
  const ctx = useOutletContext<ContextoMarco | undefined>();
  if (!ctx) return <>{children}</>;
  return ctx.ranura ? createPortal(children, ctx.ranura) : null;
}
