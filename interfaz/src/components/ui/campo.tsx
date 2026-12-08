import { cloneElement, useId, type ReactElement, type ReactNode } from 'react';
import { cn } from '@/lib/utils';

interface CampoProps {
  etiqueta: string;
  /** El control (input, select…): recibe id, aria-describedby y aria-invalid. */
  children: ReactElement<{ id?: string; 'aria-describedby'?: string; 'aria-invalid'?: boolean }>;
  pista?: ReactNode;
  error?: string | null | undefined;
  ancho?: boolean;
}

/** Etiqueta, pista y error asociados al control; el error se anuncia con role=alert. */
export function Campo({ etiqueta, children, pista, error, ancho = false }: CampoProps) {
  const id = useId();
  const ids = [pista ? `${id}-pista` : '', error ? `${id}-error` : ''].filter(Boolean).join(' ');
  const control = cloneElement(children, {
    id,
    ...(ids ? { 'aria-describedby': ids } : {}),
    ...(error ? { 'aria-invalid': true } : {}),
  });
  return (
    <div className={cn('grid gap-1.5', ancho && 'sm:col-span-2')}>
      <label htmlFor={id} className="text-sm font-semibold">{etiqueta}</label>
      {control}
      {pista ? <p id={`${id}-pista`} className="cb-faint text-sm">{pista}</p> : null}
      {error ? <p id={`${id}-error`} role="alert" className="text-sm font-semibold text-[var(--cb-down)]">{error}</p> : null}
    </div>
  );
}
