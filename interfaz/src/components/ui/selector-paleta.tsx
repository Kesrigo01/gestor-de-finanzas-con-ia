import { useId } from 'react';
import { NOMBRES_PALETA, PALETAS, type Paleta } from '@/lib/preferencias';

const MUESTRAS: Record<Paleta, string[]> = {
  mono: ['#121212', '#8e8e89', '#e2e2de'],
  pastel: ['#2a6f9a', '#a7e1ca', '#f6b4a3'],
  ocean: ['#173f5f', '#9fcbef', '#9fdce0'],
  sage: ['#2f6b4f', '#bfe0c4', '#ece2a8'],
};

/** Paleta del dispositivo: radios nativos con muestra de color y nombre (el color no es la única clave). */
export function SelectorPaleta({ valor, onCambio }: { valor: Paleta; onCambio: (p: Paleta) => void }) {
  const nombre = useId();
  return (
    <fieldset className="m-0 flex flex-wrap gap-2 border-0 p-0">
      <legend className="sr-only">Paleta de color</legend>
      {PALETAS.map((p) => (
        <label
          key={p}
          className="cb-well flex min-h-11 cursor-pointer items-center gap-2 rounded-full px-3 text-sm font-semibold has-[:checked]:bg-[var(--cb-pill)] has-[:checked]:text-[var(--cb-on-pill)] has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-[var(--cb-text)]"
        >
          <input type="radio" name={nombre} value={p} checked={valor === p} onChange={() => onCambio(p)} className="sr-only" />
          <span className="flex" aria-hidden="true">
            {MUESTRAS[p].map((c) => <i key={c} className="-ml-1 h-4 w-4 rounded-full first:ml-0" style={{ background: c, boxShadow: '0 0 0 2px var(--cb-bg)' }} />)}
          </span>
          {NOMBRES_PALETA[p]}
        </label>
      ))}
    </fieldset>
  );
}
