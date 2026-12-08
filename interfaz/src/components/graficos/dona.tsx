/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 * Adaptado: cuatro categorías y «Otras»; la lista es el control y el dibujo es decorativo.
 */
import { m } from 'motion/react';
import { useState } from 'react';
import { Cuenta } from '@/components/ui/cuenta';
import { InfoPunto } from '@/components/ui/infopunto';
import { aNumero, enteroATexto, segmentos } from '@/lib/geometria';
import { formatearNumero, formatearPorcentaje } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import { EstadoVacio } from '@/components/ui/estados';
import { IN_OUT, useT } from '@/lib/movimiento';
import type { Distribucion } from '@/api/tipos';

const HUECO = 1.4;

/** Categoría con reembolso neto (gasto negativo), tal como la da el servidor en `categorias`. */
export interface Reembolso {
  nombre: string;
  gasto: string;
}

export function Dona({ datos, total, reembolsos = [] }: { datos: Distribucion; total: string; reembolsos?: readonly Reembolso[] }) {
  const T = useT();
  const partes = datos.partes;
  const [sobre, setSobre] = useState(-1);
  const [fijo, setFijo] = useState(-1);
  const foco = sobre >= 0 ? sobre : fijo;
  const segs = segmentos(partes.map((p) => aNumero(p.participacion)));
  const mayor = partes.reduce((b, p, j) => (aNumero(p.participacion) > aNumero(partes[b]?.participacion) ? j : b), 0);
  const k = foco < 0 ? mayor : foco;
  const p = partes[k];
  const pct = (s: string) => formatearPorcentaje(s, 1);
  const hayReembolsos = datos.excluidas > 0 || reembolsos.length > 0;
  const nota = hayReembolsos ? (
    <div className="cb-faint mt-2 grid gap-1 text-sm">
      <p>
        {datos.excluidas === 1 ? '1 categoría con reembolso neto queda fuera' : `${formatearNumero(String(datos.excluidas))} categorías con reembolso neto quedan fuera`} del reparto.
        {' '}El gasto neto de arriba ya las descuenta; por eso las partes pueden sumar más que ese total.
      </p>
      {reembolsos.length > 0 ? (
        <ul className="m-0 list-none p-0">
          {reembolsos.map((r, i) => <li key={`${r.nombre}-${i}`}>{r.nombre}: {copExacto(r.gasto)}</li>)}
        </ul>
      ) : null}
    </div>
  ) : null;

  return (
    <>
      <header className="mb-3.5 flex min-h-8 items-center">
        <h2 className="flex items-center gap-1.5 text-base font-semibold">
          Gasto por categoría <InfoPunto texto="Las cuatro categorías con más gasto neto del mes y «Otras». Los porcentajes suman 100,0." etiqueta="Qué muestra la distribución" />
        </h2>
      </header>
      {partes.length === 0 ? (
        <>
          <EstadoVacio titulo="Sin gasto por repartir" texto="Este mes no hay gasto neto positivo en ninguna categoría." />
          {nota}
        </>
      ) : (
      <div className="grid grid-cols-[minmax(0,1fr)_168px] items-center gap-[18px] max-sm:grid-cols-1">
        <div className="min-w-0">
          <p className="text-[26px] font-semibold leading-[1.1] tracking-[-0.025em] [overflow-wrap:anywhere]">{total}</p>
          <p className="cb-faint mt-1.5 text-sm">gasto neto del mes</p>
          <ul className="m-0 mt-3.5 grid list-none gap-0.5 p-0">
            {partes.map((parte, i) => (
              <li key={`${parte.tipo}-${parte.categoria_id ?? i}`}>
                <button
                  type="button"
                  aria-pressed={fijo === i}
                  aria-label={`${parte.nombre}: ${copExacto(parte.gasto)} (${pct(parte.participacion)})`}
                  onPointerEnter={(e) => { if (e.pointerType === 'mouse') setSobre(i); }}
                  onPointerLeave={(e) => { if (e.pointerType === 'mouse') setSobre(-1); }}
                  onFocus={() => setSobre(i)}
                  onBlur={() => setSobre(-1)}
                  onClick={() => setFijo((f) => (f === i ? -1 : i))}
                  className={`-ml-2 flex min-h-11 w-full items-center gap-[9px] rounded-[9px] px-2 py-1.5 transition-[background-color,opacity] duration-200 hover:bg-[var(--cb-well)] ${foco >= 0 && foco !== i ? 'opacity-60' : ''}`}
                >
                  <i className="h-3 w-3 flex-none rounded-[3px]" style={{ background: `var(--cb-s${i + 1})` }} aria-hidden="true" />
                  <span className="cb-muted flex-1 text-left text-sm">{parte.nombre}</span>
                  <span className="text-sm font-semibold">{copExacto(parte.gasto)}</span>
                  <span className="cb-faint w-14 text-right text-sm">{pct(parte.participacion)}</span>
                </button>
              </li>
            ))}
          </ul>
          {nota}
        </div>
        <div className="relative aspect-square w-[168px] max-sm:row-start-1 max-sm:w-40 max-sm:justify-self-center" aria-hidden="true">
          <svg viewBox="0 0 160 160" className="block h-full w-full overflow-visible">
            <circle cx="80" cy="80" r="62" fill="none" stroke="var(--cb-well)" strokeWidth={20} />
            {segs.map((s, i) => (
              <m.circle
                key={i}
                cx="80" cy="80" r="62" fill="none" strokeWidth={20}
                stroke={`var(--cb-s${i + 1})`}
                initial={{ pathLength: 0, rotate: -90 }}
                animate={{ pathLength: Math.max(0, s.largo - HUECO) / 100, rotate: -90 + (s.inicio + HUECO / 2) * 3.6, opacity: foco < 0 || foco === i ? 1 : 0.4 }}
                transition={T({ pathLength: { duration: 0.8, ease: IN_OUT, delay: 0.2 + i * 0.1 }, rotate: { duration: 0.8, ease: IN_OUT, delay: 0.2 + i * 0.1 }, default: { duration: 0.35 } })}
                style={{ originX: '50%', originY: '50%' }}
              />
            ))}
          </svg>
          <div className="pointer-events-none absolute inset-0 grid place-content-center text-center">
            {p ? (
              <>
                <b className="text-[26px] font-semibold leading-[1.1] tracking-[-0.03em]">
                  <Cuenta valor={aNumero(p.participacion)} texto={pct(p.participacion)} formato={(n) => `${formatearNumero(enteroATexto(n))}\u00a0%`} duracion={0.5} />
                </b>
                <small className="cb-faint text-sm">{p.nombre}</small>
              </>
            ) : null}
          </div>
        </div>
      </div>
      )}
    </>
  );
}
