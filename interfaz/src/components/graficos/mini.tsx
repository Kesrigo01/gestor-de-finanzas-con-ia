/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 * Adaptado: datos del servidor, guardas con series vacías o planas, sin sombras de muestra.
 */
import { m } from 'motion/react';
import { useId } from 'react';
import { Cuenta } from '@/components/ui/cuenta';
import { enteroATexto, fraccionMini, limitar, puntosLinea, redondear1, trazo } from '@/lib/geometria';
import { formatearNumero } from '@/lib/formato';
import { BACK_SUAVE, EXPO, IN_OUT, useT } from '@/lib/movimiento';

const hueco = (cls: string) => <span className={`cb-well block rounded-lg ${cls}`} aria-hidden="true" />;

/** Barras verticales de los últimos meses; la última, resaltada. Sin datos: hueco. */
export function MiniBarras({ valores, retraso = 0.2 }: { valores: readonly number[]; retraso?: number }) {
  const T = useT();
  const max = Math.max(0, ...valores.map((v) => Math.abs(v)));
  if (valores.length === 0 || max === 0) return hueco('h-10 w-[84px]');
  return (
    <span className="flex h-[42px] items-stretch gap-[5px]">
      {valores.map((v, i) => (
        <span key={i} className="cb-well relative w-[13px] overflow-hidden rounded-[5px]">
          <m.span
            className="absolute inset-0 rounded-[5px]"
            style={{ background: i === valores.length - 1 ? 'var(--cb-primary)' : 'var(--cb-c2)' }}
            initial={{ y: '100%' }}
            animate={{ y: `${(1 - fraccionMini(Math.abs(v) * 0.92, max)) * 100}%` }}
            transition={T({ duration: 0.6, ease: EXPO, delay: retraso + i * 0.05 })}
          />
        </span>
      ))}
    </span>
  );
}

/** Línea de los últimos meses con área y punto final. */
export function MiniLinea({ valores, retraso = 0.2 }: { valores: readonly number[]; retraso?: number }) {
  const id = useId().replace(/:/g, '');
  const T = useT();
  const hay = valores.length > 1 && Math.max(...valores) !== Math.min(...valores);
  if (valores.length === 0) return hueco('h-10 w-[84px]');
  const pts = puntosLinea(valores, 84, 40, 4);
  const linea = trazo(pts);
  const fin = pts[pts.length - 1] ?? [80, 20];
  return (
    <svg viewBox="0 0 84 40" className="h-10 w-[84px] overflow-visible">
      <defs>
        <linearGradient id={`${id}g`} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" style={{ stopColor: 'var(--cb-c1)', stopOpacity: 0.28 }} />
          <stop offset="1" style={{ stopColor: 'var(--cb-c1)', stopOpacity: 0 }} />
        </linearGradient>
      </defs>
      {hay ? <m.path d={`${linea} L${redondear1(fin[0])} 40 L4 40 Z`} fill={`url(#${id}g)`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={T({ duration: 0.5, delay: retraso + 0.35 })} /> : null}
      <m.path d={linea} fill="none" stroke="var(--cb-c1)" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={T({ duration: 0.8, ease: IN_OUT, delay: retraso })} />
      <m.circle cx={fin[0]} cy={fin[1]} r={3.2} fill="var(--cb-surface)" stroke="var(--cb-c1)" strokeWidth={2.2} initial={{ scale: 0 }} animate={{ scale: 1 }} transition={T({ duration: 0.4, ease: BACK_SUAVE, delay: retraso + 0.7 })} />
    </svg>
  );
}

/** Anillo con el porcentaje en el centro (el texto exacto lo da el servidor, ya formateado). */
export function MiniAnillo({ fraccion, texto, retraso = 0.2 }: { fraccion: number; texto: string; retraso?: number }) {
  const T = useT();
  const f = limitar(Number.isFinite(fraccion) ? fraccion : 0, 0, 1);
  return (
    <span className="relative h-[46px] w-[46px]">
      <svg viewBox="0 0 44 44" className="h-full w-full -rotate-90" aria-hidden="true">
        <circle cx="22" cy="22" r="17" fill="none" strokeWidth={5} stroke="var(--cb-well)" />
        <m.circle cx="22" cy="22" r="17" fill="none" strokeWidth={5} stroke="var(--cb-c3)" strokeLinecap="round" initial={{ pathLength: 0 }} animate={{ pathLength: f }} transition={T({ duration: 0.9, ease: IN_OUT, delay: retraso })} />
      </svg>
      <b className="absolute inset-0 grid place-items-center text-xs font-semibold">
        <Cuenta valor={f * 100} texto={texto} formato={(n) => `${formatearNumero(enteroATexto(n))}\u00a0%`} duracion={0.9} retraso={retraso} />
      </b>
    </span>
  );
}
