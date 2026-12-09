/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 * Adaptado: enlaces con aria-current; en móvil, inicio, movimientos, consejos y «Más».
 */
import { m } from 'motion/react';
import { MoreHorizontal } from 'lucide-react';
import { forwardRef, type ReactNode } from 'react';
import { NavLink } from 'react-router';
import { EXPO, useT } from '@/lib/movimiento';
import { BotonTema } from './boton-tema';
import { DOCK, PAGINAS, type IdPagina } from './navegacion';

function EnlaceDock({ id, className = '' }: { id: IdPagina; className?: string }) {
  const p = PAGINAS[id];
  return (
    <NavLink to={p.ruta} end={p.ruta === '/'} aria-label={p.titulo} className={`cb-dock-btn ${className}`}>
      <p.icono size={18} aria-hidden="true" />
      <span className="cb-tipr" aria-hidden="true">{p.titulo}</span>
    </NavLink>
  );
}

export const BotonMas = forwardRef<HTMLButtonElement, { abierto: boolean; onClick: () => void; actual: boolean }>(function BotonMas({ abierto, onClick, actual }, ref) {
  return (
    <button
      ref={ref}
      type="button"
      onClick={onClick}
      aria-label="Más páginas"
      aria-haspopup="dialog"
      aria-expanded={abierto}
      data-on={actual ? 'true' : undefined}
      className="cb-dock-btn lg:hidden"
    >
      <MoreHorizontal size={18} aria-hidden="true" />
    </button>
  );
});

/** Píldora oscura en el borde izquierdo (lg+) y barra inferior en móvil. */
export function Dock({ botonMas }: { botonMas: ReactNode }) {
  const T = useT();
  return (
    <div className="fixed inset-x-0 bottom-[max(12px,env(safe-area-inset-bottom))] z-40 flex justify-center lg:absolute lg:inset-x-auto lg:bottom-0 lg:left-5 lg:top-0 lg:items-center">
      <m.nav
        aria-label="Herramientas"
        className="relative flex gap-1 rounded-full bg-[var(--cb-dock)] p-1.5 text-[var(--cb-on-dock)] shadow-[0_20px_40px_-18px_rgba(10,20,30,.5)] lg:flex-col lg:p-2 dark:shadow-[inset_0_0_0_1px_var(--cb-line-2),0_20px_40px_-18px_rgba(0,0,0,.6)]"
        initial={{ opacity: 0, scale: 0.92 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={T({ duration: 0.5, ease: EXPO, delay: 0.05 })}
      >
        <EnlaceDock id="resumen" className="lg:hidden" />
        <EnlaceDock id="movimientos" className="lg:hidden" />
        <EnlaceDock id="consejos" className="lg:hidden" />
        <span className="mx-1 my-2.5 w-px bg-white/15 lg:hidden" aria-hidden="true" />
        {DOCK.map((id) => <EnlaceDock key={id} id={id} className="max-lg:hidden" />)}
        {botonMas}
        <span className="mx-1 my-2.5 w-px bg-white/15 lg:mx-2.5 lg:my-1 lg:h-px lg:w-auto" aria-hidden="true" />
        <BotonTema />
      </m.nav>
    </div>
  );
}
