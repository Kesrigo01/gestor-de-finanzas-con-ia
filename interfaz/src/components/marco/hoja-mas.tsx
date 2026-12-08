/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { Link, useLocation } from 'react-router';
import { Hoja } from '@/components/ui/hoja';
import { MAS_MOVIL, PAGINAS } from './navegacion';

/** Hoja «Más» del móvil, sobre <dialog> modal. */
export function HojaMas({ abierta, onCerrar }: { abierta: boolean; onCerrar: () => void }) {
  const { pathname } = useLocation();
  return (
    <Hoja abierta={abierta} onCerrar={onCerrar} titulo="Más páginas">
      <nav aria-label="Más páginas">
        <ul className="m-0 grid list-none gap-0.5 p-0">
          {MAS_MOVIL.map((id) => {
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
    </Hoja>
  );
}
