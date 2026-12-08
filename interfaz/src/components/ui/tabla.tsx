import type { ReactNode, TdHTMLAttributes } from 'react';
import { cn } from '@/lib/utils';

/**
 * Tabla semántica que en pantallas estrechas se apila como tarjetas. Al cambiar `display`,
 * algunos navegadores pierden la semántica de tabla: se declara con roles y cada celda lleva su
 * etiqueta (`data-label`), que también se dibuja como rótulo en la vista apilada.
 */
export function Tabla({ titulo, children, className }: { titulo: string; children: ReactNode; className?: string }) {
  return (
    <div className="cb-scroll min-w-0 overflow-x-auto">
      <table role="table" className={cn('w-full border-collapse text-left text-[15px] max-md:block', className)}>
        <caption className="sr-only">{titulo}</caption>
        {children}
      </table>
    </div>
  );
}

export function Cabecera({ children }: { children: ReactNode }) {
  return (
    <thead role="rowgroup" className="max-md:sr-only">
      <tr role="row">{children}</tr>
    </thead>
  );
}

export function Th({ children, num = false }: { children: ReactNode; num?: boolean }) {
  return (
    <th role="columnheader" scope="col" className={cn('cb-muted whitespace-nowrap px-3 py-2 text-sm font-semibold', num && 'text-right')}>
      {children}
    </th>
  );
}

export function Cuerpo({ children }: { children: ReactNode }) {
  return <tbody role="rowgroup" className="max-md:block">{children}</tbody>;
}

export function Fila({ children, apagada = false, ...resto }: { children: ReactNode; apagada?: boolean } & Record<`data-${string}`, string>) {
  return (
    <tr
      role="row"
      className={cn('border-t border-[var(--cb-line)] align-top max-md:mb-3 max-md:block max-md:rounded-2xl max-md:border max-md:p-2', apagada && 'opacity-60')}
      {...resto}
    >
      {children}
    </tr>
  );
}

interface CeldaProps extends Omit<TdHTMLAttributes<HTMLTableCellElement>, 'role'> {
  etiqueta: string;
  num?: boolean;
  /** Primera columna: encabezado de fila. */
  fila?: boolean;
}

export function Celda({ etiqueta, num = false, fila = false, className, children, ...resto }: CeldaProps) {
  const comun = cn(
    'min-w-0 break-words px-3 py-2.5 max-md:grid max-md:grid-cols-[7.5rem_minmax(0,1fr)] max-md:gap-2 max-md:px-2 max-md:py-1.5',
    'max-md:before:text-sm max-md:before:font-semibold max-md:before:text-[var(--cb-muted)] max-md:before:content-[attr(data-label)]',
    num && 'text-right max-md:text-left tabular-nums',
    className,
  );
  return fila ? (
    <th role="rowheader" scope="row" data-label={etiqueta} className={cn(comun, 'font-semibold')} {...resto}>{children}</th>
  ) : (
    <td role="cell" data-label={etiqueta} className={comun} {...resto}>{children}</td>
  );
}
