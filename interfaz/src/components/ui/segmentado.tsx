/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { m } from 'motion/react';
import { useId } from 'react';
import { EXPO, useT } from '@/lib/movimiento';
import { cn } from '@/lib/utils';

interface Props<V extends string> {
  items: ReadonlyArray<{ id: V; etiqueta: string }>;
  valor: V;
  onCambio: (v: V) => void;
  etiqueta: string;
}

/**
 * Filtro de columnas iguales: grupo de radios nativos (flechas y foco del navegador).
 * La píldora solo se mueve en x.
 */
export function Segmentado<V extends string>({ items, valor, onCambio, etiqueta }: Props<V>) {
  const nombre = useId();
  const T = useT();
  const i = Math.max(0, items.findIndex((x) => x.id === valor));
  return (
    <fieldset className="cb-well relative m-0 inline-grid auto-cols-fr grid-flow-col rounded-full border-0 p-[3px]">
      <legend className="sr-only">{etiqueta}</legend>
      <span className="pointer-events-none absolute inset-y-[3px] left-[3px]" style={{ width: `calc((100% - 6px) / ${items.length})` }} aria-hidden="true">
        <m.span
          className="block h-full rounded-full bg-[var(--cb-glass-3)] shadow-[0_2px_8px_rgba(20,40,56,.1)] dark:bg-white/15"
          initial={false}
          animate={{ x: `${i * 100}%` }}
          transition={T({ duration: 0.45, ease: EXPO })}
        />
      </span>
      {items.map((it) => (
        <label
          key={it.id}
          className={cn(
            'relative z-[1] inline-flex min-h-11 cursor-pointer items-center justify-center whitespace-nowrap rounded-full px-4 text-sm font-semibold transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-[var(--cb-text)]',
            it.id === valor ? '' : 'cb-muted hover:text-[var(--cb-text)]',
          )}
        >
          <input
            type="radio"
            name={nombre}
            value={it.id}
            checked={it.id === valor}
            onChange={() => onCambio(it.id)}
            className="peer sr-only"
          />
          {it.etiqueta}
        </label>
      ))}
    </fieldset>
  );
}
