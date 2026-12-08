import type { InputHTMLAttributes, ReactNode } from 'react';
import { cn } from '@/lib/utils';

interface Props extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  children: ReactNode;
}

/** Casilla con objetivo táctil de 44 px; el texto es la etiqueta (o el aria-label si va sola). */
export function Casilla({ children, className, ...resto }: Props) {
  return (
    <label className={cn('inline-flex min-h-11 cursor-pointer items-center gap-2.5 text-[15px]', className)}>
      <input type="checkbox" className="h-5 w-5 flex-none accent-[var(--cb-pill)]" {...resto} />
      <span>{children}</span>
    </label>
  );
}
