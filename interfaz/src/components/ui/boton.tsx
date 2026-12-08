import type { ButtonHTMLAttributes } from 'react';
import { cn } from '@/lib/utils';

export interface BotonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variante?: 'base' | 'tinta' | 'fantasma';
  pequeno?: boolean;
}

/** Botón de Corbel. Objetivo táctil de 44 px como mínimo. */
export function Boton({ variante = 'base', pequeno = false, className, type = 'button', ...resto }: BotonProps) {
  return (
    <button
      type={type}
      className={cn('cb-btn', variante === 'tinta' && 'cb-btn-ink', variante === 'fantasma' && 'cb-btn-ghost', pequeno && 'cb-btn-sm', className)}
      {...resto}
    />
  );
}
