/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { m } from 'motion/react';
import type { ReactNode } from 'react';
import { EXPO, useT } from '@/lib/movimiento';

/** Tarjeta que aterriza en orden de lectura: sube, un toque de escala y se asienta (≤600 ms). */
export function Entrada({ i = 0, className = '', children, etiqueta, como = 'section' }: {
  i?: number; className?: string; children: ReactNode; etiqueta?: string; como?: 'section' | 'div';
}) {
  const T = useT();
  const Comp = como === 'section' ? m.section : m.div;
  return (
    <Comp
      {...(etiqueta ? { 'aria-label': etiqueta } : {})}
      className={className}
      initial={{ opacity: 0, y: 20, scale: 0.99 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={T({ duration: 0.55, ease: EXPO, delay: 0.03 + i * 0.05 })}
    >
      {children}
    </Comp>
  );
}
