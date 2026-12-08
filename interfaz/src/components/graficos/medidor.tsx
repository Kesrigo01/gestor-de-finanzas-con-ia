/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 * Adaptado: «Sales score» pasa a «Presupuesto usado»; no es una nota financiera.
 */
import { animate, m, useMotionValue, useMotionValueEvent, useTransform } from 'motion/react';
import { useEffect, useId, useState } from 'react';
import { EstadoVacio } from '@/components/ui/estados';
import { Cuenta } from '@/components/ui/cuenta';
import { aNumero, enteroATexto, limitar } from '@/lib/geometria';
import { formatearNumero, formatearPorcentaje, sinSigno } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import { IN_OUT, useReducir } from '@/lib/movimiento';
import type { PresupuestoTotal } from '@/api/tipos';

const TICKS = 31;
const ARCO = 'M30 125 A90 90 0 0 1 210 125';
const MARCAS = Array.from({ length: TICKS }, (_, i) => {
  const a = Math.PI - (i / (TICKS - 1)) * Math.PI;
  const r1 = 104, r2 = i % 5 === 0 ? 113 : 109;
  return { x1: 120 + r1 * Math.cos(a), y1: 125 - r1 * Math.sin(a), x2: 120 + r2 * Math.cos(a), y2: 125 - r2 * Math.sin(a) };
});

/** Un valor interpolado mueve el arco, la perilla, las marcas y la cifra. Arco 0–100 %; el texto no se limita. */
function Arco({ pct, etiqueta }: { pct: number; etiqueta: string }) {
  const id = useId().replace(/:/g, '');
  const reducir = useReducir();
  const v = useMotionValue(0);
  const largo = useTransform(v, (x) => x / 100);
  const kx = useTransform(v, (x) => 120 + 90 * Math.cos(Math.PI - (x / 100) * Math.PI));
  const ky = useTransform(v, (x) => 125 - 90 * Math.sin(Math.PI - (x / 100) * Math.PI));
  const [encendidas, setEncendidas] = useState(-1);
  useMotionValueEvent(v, 'change', (x) => {
    const n = x > 0.5 ? Math.round((x / 100) * (TICKS - 1)) : -1;
    setEncendidas((p) => (p === n ? p : n));
  });
  useEffect(() => {
    if (reducir) {
      v.set(pct);
      return;
    }
    const c = animate(v, pct, { duration: 1, delay: 0.15, ease: IN_OUT });
    return () => c.stop();
  }, [pct, reducir, v]);
  return (
    <svg viewBox="0 0 240 136" className="block h-auto w-full overflow-visible" role="img" aria-label={etiqueta}>
      <defs>
        <linearGradient id={`${id}g`} x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" style={{ stopColor: 'var(--cb-c2)' }} />
          <stop offset=".55" style={{ stopColor: 'var(--cb-c1)' }} />
          <stop offset="1" style={{ stopColor: 'var(--cb-c4)' }} />
        </linearGradient>
      </defs>
      <g>
        {MARCAS.map((t, i) => (
          <line key={i} x1={t.x1} y1={t.y1} x2={t.x2} y2={t.y2} stroke="var(--cb-primary)" strokeWidth={2} strokeLinecap="round" style={{ opacity: i <= encendidas ? 0.85 : 0.14, transition: 'opacity .25s' }} />
        ))}
      </g>
      <path d={ARCO} fill="none" stroke="var(--cb-well)" strokeWidth={16} strokeLinecap="round" />
      <m.path d={ARCO} fill="none" stroke={`url(#${id}g)`} strokeWidth={16} strokeLinecap="round" style={{ pathLength: largo }} />
      <m.circle r={10} cx={kx} cy={ky} fill="var(--cb-surface)" stroke="var(--cb-primary)" strokeWidth={3} />
      <m.circle r={4} cx={kx} cy={ky} fill="var(--cb-primary)" />
    </svg>
  );
}

export function Medidor({ datos, mes }: { datos: PresupuestoTotal | null; mes?: string }) {
  if (!datos) {
    return <EstadoVacio titulo="Aún no hay presupuestos" texto="Fije un tope a alguna categoría de gasto para ver cuánto lleva usado." enlace={{ href: mes ? `/presupuestos?mes=${mes}` : '/presupuestos', etiqueta: 'Fijar presupuestos' }} />;
  }
  const pct = limitar(aNumero(datos.porcentaje_usado), 0, 100);
  const textoPct = formatearPorcentaje(datos.porcentaje_usado, 1);
  const resto = datos.excedido
    ? `Excedido en ${copExacto(sinSigno(datos.restante))}`
    : `Quedan ${copExacto(datos.restante)}`;
  return (
    <div>
      <div className="relative mx-auto mt-0.5 w-full max-w-[290px]">
        <Arco pct={pct} etiqueta={`Presupuesto usado: ${textoPct}${datos.excedido ? ', excedido' : ''}`} />
        <div className="absolute inset-x-0 bottom-0 grid justify-items-center gap-0.5">
          <b className="text-[34px] font-semibold leading-none tracking-[-0.035em]">
            <Cuenta valor={aNumero(datos.porcentaje_usado)} texto={textoPct} formato={(n) => `${formatearNumero(enteroATexto(n))}\u00a0%`} duracion={1} retraso={0.15} />
          </b>
          <small className="cb-faint text-sm">{datos.excedido ? 'del presupuesto (excedido)' : 'del presupuesto'}</small>
        </div>
      </div>
      <div className="mt-4 grid gap-1">
        <h3 className="text-base font-semibold">{resto}</h3>
        <p className="cb-muted text-sm">
          Gastado {copExacto(datos.gastado)} de {copExacto(datos.presupuesto)}. Es gastado ÷ presupuesto, solo de las categorías con tope.
        </p>
        {datos.categorias.length > 0 ? <p className="cb-muted text-sm">Incluye: {datos.categorias.join(', ')}.</p> : null}
      </div>
    </div>
  );
}
