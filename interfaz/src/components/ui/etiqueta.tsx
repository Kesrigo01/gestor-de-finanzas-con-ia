import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/** Marca breve (estado, origen). El sentido va en el texto, nunca solo en el color. */
export function Etiqueta({ children, tono = 'suave', className }: { children: ReactNode; tono?: 'suave' | 'aviso' | 'error'; className?: string }) {
  return (
    <span
      data-etiqueta=""
      className={cn(
        'inline-flex min-h-6 items-center rounded-full px-2.5 text-sm font-semibold',
        tono === 'suave' && 'cb-well',
        tono === 'aviso' && 'bg-[var(--cb-well)] outline outline-1 outline-[var(--cb-line-2)]',
        tono === 'error' && 'bg-[var(--cb-down-soft)] text-[var(--cb-down)]',
        className,
      )}
    >
      {children}
    </span>
  );
}
