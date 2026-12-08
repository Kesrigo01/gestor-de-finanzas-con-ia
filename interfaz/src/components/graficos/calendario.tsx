/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 * Adaptado: mapa de calor semana del mes × día de semana, como tabla con teclado y detalle por foco o tacto.
 */
import { m } from 'motion/react';
import { useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { InfoPunto } from '@/components/ui/infopunto';
import { formatearCOP, formatearFecha, DIAS_CORTOS, DIAS_LARGOS, sentidoDecimal } from '@/lib/formato';
import { BACK_SUAVE, useReducir } from '@/lib/movimiento';
import type { Calendario as DatosCalendario, DiaCalendario } from '@/api/tipos';

export function Calendario({ datos, titulo = 'Gasto por día' }: { datos: DatosCalendario; titulo?: string }) {
  const reducir = useReducir();
  const filas = useMemo(() => {
    const por = new Map<number, Map<number, DiaCalendario>>();
    for (const d of datos.dias) {
      if (!por.has(d.semana)) por.set(d.semana, new Map());
      por.get(d.semana)?.set(d.dia_semana, d);
    }
    return [...por.entries()].sort((a, b) => a[0] - b[0]);
  }, [datos.dias]);

  const primero = datos.dias[0];
  const [foco, setFoco] = useState<string | null>(primero?.fecha ?? null);
  const [detalle, setDetalle] = useState<DiaCalendario | null>(null);
  const celdas = useRef<Map<string, HTMLButtonElement>>(new Map());
  const porFecha = useMemo(() => new Map(datos.dias.map((d) => [d.fecha, d])), [datos.dias]);

  const ver = (d: DiaCalendario) => { setFoco(d.fecha); setDetalle(d); };
  const mover = (d: DiaCalendario, dsemana: number, ddia: number) => {
    // la siguiente celda con día en esa dirección (hay huecos antes y después del mes)
    let s = d.semana, c = d.dia_semana;
    for (let k = 0; k < 60; k++) {
      c += ddia; s += dsemana;
      if (c > 6) { c = 0; s += 1; }
      if (c < 0) { c = 6; s -= 1; }
      const alvo = datos.dias.find((x) => x.semana === s && x.dia_semana === c);
      if (alvo) { celdas.current.get(alvo.fecha)?.focus(); ver(alvo); return; }
      if (s < 1 || s > 8) return;
    }
  };
  const alTeclear = (d: DiaCalendario) => (e: KeyboardEvent<HTMLButtonElement>) => {
    const mapa: Record<string, [number, number]> = { ArrowRight: [0, 1], ArrowLeft: [0, -1], ArrowDown: [1, 0], ArrowUp: [-1, 0] };
    const mv = mapa[e.key];
    if (!mv) return;
    e.preventDefault();
    mover(d, mv[0], mv[1]);
  };

  const texto = (d: DiaCalendario) => {
    const neto = sentidoDecimal(d.gasto) === 'baja';
    const mov = d.movimientos === 1 ? '1 movimiento' : `${d.movimientos} movimientos`;
    return `${DIAS_LARGOS[d.dia_semana] ?? ''} ${formatearFecha(d.fecha)}: ${formatearCOP(d.gasto)}${neto ? ' (reembolso neto)' : ''}, ${mov}`;
  };

  return (
    <div>
      <header className="mb-3.5 flex min-h-8 items-center gap-2.5">
        <h2 className="flex items-center gap-1.5 text-base font-semibold">
          {titulo} <InfoPunto texto="Gasto neto de cada día del mes. Más oscuro, más gasto. Los días fuera del mes quedan vacíos; un reembolso neto aparece sin color y con su importe en el detalle." etiqueta="Cómo leer el calendario" />
        </h2>
        <div className="cb-faint ml-auto flex items-center gap-1 text-xs" aria-hidden="true">
          <span className="mx-[3px]">Menos</span>
          {[0, 1, 2, 3, 4].map((l) => <i key={l} className={`cb-heat h-3.5 w-3.5 rounded ${l >= 3 ? 'max-sm:hidden' : ''}`} style={{ background: `var(--cb-heat-${l})` }} />)}
          <span className="mx-[3px]">Más</span>
        </div>
      </header>

      <table className="w-full table-fixed border-separate [border-spacing:5px] max-sm:[border-spacing:3px]">
        <caption className="sr-only">{titulo}: semanas del mes por día de la semana. Use las flechas para moverse entre días.</caption>
        <thead>
          <tr>
            <td className="w-[44px] max-sm:w-9" />
            {DIAS_CORTOS.map((d, i) => <th key={d} scope="col" abbr={DIAS_LARGOS[i] ?? d} className="cb-faint text-center text-xs font-medium">{d}</th>)}
          </tr>
        </thead>
        <tbody>
          {filas.map(([semana, dias], r) => (
            <tr key={semana}>
              <th scope="row" className="cb-faint whitespace-nowrap text-left text-xs font-medium">Sem. {semana}</th>
              {DIAS_CORTOS.map((_, c) => {
                const d = dias.get(c);
                if (!d) return <td key={c} className="h-11" />;
                const dia = Number(d.fecha.slice(8, 10));
                const activo = detalle?.fecha === d.fecha;
                return (
                  <td key={c} className="h-11 p-0">
                    <m.button
                      ref={(el) => { if (el) celdas.current.set(d.fecha, el); else celdas.current.delete(d.fecha); }}
                      type="button"
                      tabIndex={foco === d.fecha ? 0 : -1}
                      aria-label={texto(d)}
                      onClick={() => ver(d)}
                      onFocus={() => ver(d)}
                      onPointerEnter={(e) => { if (e.pointerType === 'mouse') setDetalle(d); }}
                      onPointerLeave={(e) => { if (e.pointerType === 'mouse') setDetalle(null); }}
                      onKeyDown={alTeclear(d)}
                      className="cb-heat block h-11 w-full rounded-[10px] text-xs font-semibold max-sm:rounded-[7px]"
                      style={{
                        background: `var(--cb-heat-${d.nivel})`,
                        color: `var(--cb-hi${d.nivel})`,
                        boxShadow: activo ? '0 0 0 2px var(--cb-surface), 0 0 0 4px var(--cb-text)' : undefined,
                      }}
                      initial={reducir ? false : { scale: 0.4, opacity: 0 }}
                      animate={{ scale: 1, opacity: 1 }}
                      transition={reducir ? { duration: 0 } : { duration: 0.45, ease: BACK_SUAVE, delay: 0.1 + (r * 7 + c) * 0.012 }}
                    >
                      <span aria-hidden="true">{dia}</span>
                    </m.button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>

      <p className="cb-tip mt-3 min-h-11 rounded-xl px-3 py-2 text-sm" aria-live="polite">
        {detalle ? texto(detalle) : foco && porFecha.get(foco) ? 'Elija un día para ver su gasto.' : 'Sin días para mostrar.'}
      </p>
    </div>
  );
}
