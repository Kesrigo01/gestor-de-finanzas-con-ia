/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { AnimatePresence, m } from 'motion/react';
import { ChevronDown } from 'lucide-react';
import { useEffect, useRef, type RefObject } from 'react';
import { Link, useLocation } from 'react-router';
import { SUAVE, useT } from '@/lib/movimiento';
import { MAS, PAGINAS } from './navegacion';

export function ChevronMas({ abierto }: { abierto: boolean }) {
  return <ChevronDown size={14} strokeWidth={2.4} aria-hidden="true" className={`-ml-0.5 transition-transform ${abierto ? 'rotate-180' : ''}`} />;
}

/** Menú «Más» de la barra superior: Escape y clic fuera lo cierran y devuelven el foco al disparador. */
export function MenuMas({ abierto, onCerrar, disparador }: { abierto: boolean; onCerrar: () => void; disparador: RefObject<HTMLElement | null> }) {
  return <AnimatePresence>{abierto ? <Panel onCerrar={onCerrar} disparador={disparador} /> : null}</AnimatePresence>;
}

function Panel({ onCerrar, disparador }: { onCerrar: () => void; disparador: RefObject<HTMLElement | null> }) {
  const ref = useRef<HTMLDivElement>(null);
  const T = useT();
  const { pathname } = useLocation();
  useEffect(() => {
    ref.current?.querySelector<HTMLElement>('a')?.focus();
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { onCerrar(); disparador.current?.focus(); }
    };
    const alPulsar = (e: PointerEvent) => {
      const t = e.target as Node;
      if (!ref.current?.contains(t) && !disparador.current?.contains(t)) onCerrar();
    };
    window.addEventListener('keydown', alTeclear);
    window.addEventListener('pointerdown', alPulsar);
    return () => { window.removeEventListener('keydown', alTeclear); window.removeEventListener('pointerdown', alPulsar); };
  }, [onCerrar, disparador]);
  return (
    <m.div
      ref={ref}
      id="menu-mas"
      className="cb-float absolute right-0 top-[calc(100%+10px)] z-50 w-[248px] rounded-[20px] p-1.5"
      initial={{ opacity: 0, y: -6, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -4, scale: 0.98, transition: { duration: 0.12 } }}
      transition={T({ duration: 0.25, ease: SUAVE })}
      style={{ transformOrigin: 'top right' }}
    >
      <nav aria-label="Más páginas">
        <ul className="m-0 grid list-none gap-0.5 p-0">
          {MAS.map((id) => {
            const p = PAGINAS[id];
            const on = pathname === p.ruta;
            return (
              <li key={id}>
                <Link
                  to={p.ruta}
                  aria-current={on ? 'page' : undefined}
                  onClick={onCerrar}
                  className={`flex min-h-11 w-full items-center gap-3 rounded-[14px] px-3 text-left text-[15px] font-semibold transition-colors ${on ? 'bg-[var(--cb-pill)] text-[var(--cb-on-pill)]' : 'hover:bg-[var(--cb-well)]'}`}
                >
                  <p.icono size={18} aria-hidden="true" className={on ? '' : 'cb-muted'} />
                  {p.titulo}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </m.div>
  );
}
