/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { m } from 'motion/react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Cuenta } from '@/components/ui/cuenta';
import { InfoPunto } from '@/components/ui/infopunto';
import { SUAVE, useT } from '@/lib/movimiento';

export interface KpiProps {
  i: number;
  tono: 'sky' | 'mint' | 'lemon' | 'coral';
  etiqueta: string;
  ayuda: string;
  /** Texto exacto del servidor ya formateado. */
  texto: string;
  /** Valor solo para animar el conteo. */
  valor: number;
  formato: (n: number) => string;
  /** Variación (componente Delta) y su texto («más que el mes anterior»). */
  variacion?: ReactNode;
  enlace: { href: string; etiqueta: string };
  children?: ReactNode;
}

export function Kpi({ i, tono, etiqueta, ayuda, texto, valor, formato, variacion, enlace, children }: KpiProps) {
  const T = useT();
  return (
    <m.article
      className={`cb-tile cb-${tono} grid min-w-0 grid-rows-[auto_auto_1fr] content-start gap-3 px-5 pb-4 pt-[18px] max-sm:gap-2 max-sm:p-3.5`}
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={T({ duration: 0.5, ease: SUAVE, delay: 0.12 + i * 0.05 })}
      whileHover={{ y: -3, transition: { duration: 0.4, ease: SUAVE } }}
    >
      <h2 className="cb-muted flex items-center gap-1.5 text-sm font-semibold">{etiqueta} <InfoPunto texto={ayuda} etiqueta={`Qué es: ${etiqueta}`} /></h2>
      <div className="flex items-end justify-between gap-3">
        <div className="grid min-w-0 gap-2">
          <p className="text-[26px] font-semibold leading-[1.1] tracking-[-0.025em] [overflow-wrap:anywhere] max-sm:text-[21px]">
            <Cuenta valor={valor} texto={texto} formato={formato} duracion={0.8} retraso={0.2} />
          </p>
          {variacion ? <div className="cb-faint flex flex-wrap items-center gap-1.5 text-sm">{variacion}</div> : null}
        </div>
        {children ? <div className="flex h-11 w-[84px] flex-none items-end justify-end max-sm:hidden" aria-hidden="true">{children}</div> : null}
      </div>
      <Link to={enlace.href} className="cb-muted inline-flex min-h-11 w-full items-center self-end gap-1.5 border-t border-dashed border-[var(--cb-line-2)] pt-2.5 text-left text-sm font-semibold underline decoration-[var(--cb-line-2)] underline-offset-[3px] hover:decoration-current">
        {enlace.etiqueta}
      </Link>
    </m.article>
  );
}
