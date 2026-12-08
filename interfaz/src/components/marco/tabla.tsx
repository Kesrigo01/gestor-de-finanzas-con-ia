import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/**
 * Tabla de datos con encabezados reales. En pantallas estrechas cada fila se apila (CSS) y los roles
 * ARIA explícitos conservan la semántica de tabla. Desplaza solo ella, nunca la página.
 */
export function Tabla({ titulo, columnas, children, className }: {
  titulo: string;
  columnas: ReadonlyArray<{ titulo: string; numerica?: boolean; oculta?: boolean }>;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className="cb-scroll overflow-x-auto">
      <table role="table" className={cn('cb-tabla cb-tabla-apilada', className)}>
        <caption className="sr-only">{titulo}</caption>
        <thead role="rowgroup">
          <tr role="row">
            {columnas.map((c) => (
              <th key={c.titulo} role="columnheader" scope="col" className={cn(c.numerica && 'num')}>
                {c.oculta ? <span className="sr-only">{c.titulo}</span> : c.titulo}
              </th>
            ))}
          </tr>
        </thead>
        <tbody role="rowgroup">{children}</tbody>
      </table>
    </div>
  );
}

export const Fila = ({ children }: { children: ReactNode }) => <tr role="row">{children}</tr>;
export const CeldaTitulo = ({ children }: { children: ReactNode }) => <th role="rowheader" scope="row">{children}</th>;
export const Celda = ({ etiqueta, numerica, children }: { etiqueta: string; numerica?: boolean; children: ReactNode }) => (
  <td role="cell" data-etiqueta={etiqueta} className={cn(numerica && 'num')}>{children}</td>
);
