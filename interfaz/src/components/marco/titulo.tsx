/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { m } from 'motion/react';
import { EXPO, useT } from '@/lib/movimiento';

/** Las letras suben desde una máscara por palabra. Texto real oculto + decoración; admite salto de línea. */
export function Titulo({ texto }: { texto: string }) {
  const T = useT();
  const palabras = texto.split(' ');
  let n = 0;
  return (
    <h1 className="text-[28px] font-semibold leading-[1.1] tracking-[-0.025em] [overflow-wrap:anywhere] lg:text-[clamp(28px,2.4vw,38px)]">
      <span className="sr-only">{texto}</span>
      <span aria-hidden="true">
        {palabras.map((w, wi) => (
          <span key={`${texto}-${wi}`}>
            <span className="inline-block overflow-hidden pb-[.08em] align-top -mb-[.08em]">
              {[...w].map((c, ci) => (
                <m.span key={ci} className="inline-block" initial={{ y: '110%' }} animate={{ y: 0 }} transition={T({ duration: 0.55, ease: EXPO, delay: n++ * 0.015 })}>
                  {c}
                </m.span>
              ))}
            </span>
            {wi < palabras.length - 1 ? ' ' : null}
          </span>
        ))}
      </span>
    </h1>
  );
}
