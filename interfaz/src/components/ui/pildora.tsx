/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { animate, m, useMotionValue, useTransform } from 'motion/react';
import { useCallback, useEffect, useLayoutEffect, useRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { Link } from 'react-router';
import { EXPO, IN_OUT, SUAVE, useReducir } from '@/lib/movimiento';

export interface ItemPildora {
  id: string;
  etiqueta: string;
  /** Si hay `href` es un enlace de la SPA; si no, un botón (p. ej. el menú «Más»). */
  href?: string;
  contador?: number;
  /** Algo dibujado tras la etiqueta, como el chevron de «Más». */
  final?: ReactNode;
  atributos?: ButtonHTMLAttributes<HTMLButtonElement>;
  /** Sustituye a aria-current en este elemento. */
  actual?: boolean;
  /** Texto solo para lector de pantalla, tras la etiqueta. */
  sr?: string;
  onSeleccionar?: () => void;
}

/**
 * Pestañas con una píldora cuyos dos bordes viajan por separado: se estira hacia la nueva
 * pestaña y la etiqueta cambia de color justo en su borde. Los elementos son enlaces con
 * aria-current; la copia recortada es decorativa (aria-hidden, sin foco).
 */
export function Pildora({ items, valor, etiqueta, variante }: {
  items: ItemPildora[]; valor: string | null; etiqueta: string; variante: 'tinta' | 'vidrio';
}) {
  const pista = useRef<HTMLDivElement>(null);
  const l = useMotionValue(0), r = useMotionValue(0), t = useMotionValue(0), b = useMotionValue(0), op = useMotionValue(0);
  const recorte = useTransform([l, r, t, b], ([a, c, d, e]) => `inset(${d}px ${c}px ${e}px ${a}px round 999px)`);
  const previo = useRef<[number, number] | null>(null);
  const reducir = useReducir();

  const colocar = useCallback((animado: boolean) => {
    const caja = pista.current;
    if (!caja) return;
    const el = valor ? caja.querySelector<HTMLElement>(`[data-tab="${valor}"]`) : null;
    if (!el || !el.offsetWidth) {
      op.set(0);
      previo.current = null;
      return;
    }
    const W = caja.scrollWidth, H = caja.offsetHeight;
    const L0 = el.offsetLeft, R0 = W - (el.offsetLeft + el.offsetWidth);
    t.set(el.offsetTop);
    b.set(H - (el.offsetTop + el.offsetHeight));
    const p = previo.current;
    previo.current = [L0, R0];
    if (!animado || reducir || !p) {
      l.set(L0);
      r.set(R0);
      op.set(1);
      return;
    }
    op.set(1);
    const derecha = L0 > p[0];
    animate(l, L0, { duration: derecha ? 0.5 : 0.34, ease: derecha ? IN_OUT : SUAVE });
    animate(r, R0, { duration: derecha ? 0.34 : 0.5, ease: derecha ? SUAVE : IN_OUT });
  }, [valor, reducir, l, r, t, b, op]);

  useLayoutEffect(() => { colocar(true); }, [colocar]);
  useEffect(() => {
    const caja = pista.current;
    if (!caja) return;
    const ro = new ResizeObserver(() => colocar(false));
    ro.observe(caja);
    return () => ro.disconnect();
  }, [colocar]);

  const tinta = variante === 'tinta';
  const fila = (copia: boolean) =>
    items.map((it) => {
      const on = it.id === valor;
      const cls = `inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-full font-semibold ${tinta ? 'px-4 text-sm' : 'px-[15px] text-sm'}`;
      const interior = (
        <>
          {it.etiqueta}
          {it.contador ? (
            <span className={`min-w-5 rounded-full px-1.5 text-center text-xs font-bold leading-5 ${copia && tinta ? 'bg-white/20 dark:bg-black/15' : 'cb-well'}`}>{it.contador}</span>
          ) : null}
          {it.final}
          {!copia && it.sr ? <span className="sr-only">{it.sr}</span> : null}
        </>
      );
      if (copia) return <span key={it.id} className={cls}>{interior}</span>;
      const comun = `${cls} relative z-[1] transition-colors ${tinta ? (on ? '' : 'hover:bg-[var(--cb-well)]') : on ? '' : 'cb-muted hover:text-[var(--cb-text)]'}`;
      const actual = (it.actual ?? on) ? ('page' as const) : undefined;
      return it.href !== undefined ? (
        <Link key={it.id} to={it.href} data-tab={it.id} aria-current={actual} className={comun}>{interior}</Link>
      ) : (
        <button key={it.id} type="button" data-tab={it.id} {...it.atributos} onClick={it.onSeleccionar} className={comun}>{interior}</button>
      );
    });

  return (
    <nav
      aria-label={etiqueta}
      className={`cb-noscroll min-w-0 max-w-full overflow-x-auto rounded-full ${tinta ? 'bg-[var(--cb-glass)] shadow-[inset_0_0_0_1px_var(--cb-rim)]' : 'bg-[var(--cb-glass)] shadow-[inset_0_0_0_1px_var(--cb-rim),var(--cb-shadow)] backdrop-blur-md'}`}
    >
      <div ref={pista} className="relative flex w-max gap-0.5 p-1">
        {fila(false)}
        <m.span
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 z-[2] flex gap-0.5 p-1 ${tinta ? 'bg-[var(--cb-pill)] text-[var(--cb-on-pill)]' : 'bg-[var(--cb-glass-3)] dark:bg-white/15'}`}
          style={{ clipPath: recorte, opacity: op }}
        >
          {fila(true)}
        </m.span>
      </div>
    </nav>
  );
}

export { EXPO };
