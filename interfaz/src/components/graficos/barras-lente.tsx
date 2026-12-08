/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 * Adaptado: 12 meses reales, gasto/ingreso/balance (divergente desde cero), un botón por mes,
 * tabla equivalente y sin cifras calculadas en el navegador.
 */
import { m } from 'motion/react';
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { Cuenta } from '@/components/ui/cuenta';
import { InfoPunto } from '@/components/ui/infopunto';
import { Segmentado } from '@/components/ui/segmentado';
import { aNumero, enteroATexto, escala, etiquetaEje, posY, tramo } from '@/lib/geometria';
import { formatearMes, formatearMesCorto, formatearNumero } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import { BACK_SUAVE, EXPO, useT } from '@/lib/movimiento';
import type { Evolucion } from '@/api/tipos';

type Serie = 'gasto' | 'ingreso' | 'balance';
const SERIES = [
  { id: 'gasto', etiqueta: 'Gasto' },
  { id: 'ingreso', etiqueta: 'Ingreso' },
  { id: 'balance', etiqueta: 'Balance' },
] as const;

const imp = copExacto;

const CERO = '0.00';

export function BarrasLente({ evolucion, serieInicial = 'gasto' }: { evolucion: Pick<Evolucion, 'meses' | 'promedios'>; serieInicial?: Serie }) {
  const T = useT();
  // El servidor da nulo en los meses sin datos (no son cero): aquí solo se rellena el tipo; los
  // meses sin datos nunca muestran estas cifras.
  const meses = useMemo(
    () => evolucion.meses.map((p) => ({ ...p, gasto: p.gasto ?? CERO, ingreso: p.ingreso ?? CERO, balance: p.balance ?? CERO })),
    [evolucion.meses],
  );
  const [serie, setSerie] = useState<Serie>(serieInicial);
  const ultimo = Math.max(0, meses.length - 1);
  const [fijado, setFijado] = useState(ultimo);
  const [mostrado, setMostrado] = useState(ultimo);
  const [claveTapa, setClaveTapa] = useState(0);
  const [entro, setEntro] = useState(false);
  const columnas = useRef<HTMLDivElement>(null);
  const botones = useRef<(HTMLButtonElement | null)[]>([]);

  useEffect(() => {
    const t = window.setTimeout(() => setEntro(true), 700);
    return () => window.clearTimeout(t);
  }, []);

  const n = meses.length;
  const valores = meses.map((p) => (p.tiene_datos ? aNumero(p[serie]) : 0));
  const esc = escala(valores);
  const prom = evolucion.promedios ? aNumero(evolucion.promedios[serie]) : null;
  const iM = Math.min(mostrado, Math.max(0, n - 1));
  const punto = meses[iM];
  const planoY = (i: number) => tramo(valores[i] ?? 0, esc);
  const planoLente = planoY(iM);
  const cero = posY(0, esc);
  const divergente = esc.min < 0;
  const cols = Math.max(1, n);

  const cerca = (x: number) => {
    const caja = columnas.current?.getBoundingClientRect();
    if (!caja || !caja.width) return iM;
    return Math.max(0, Math.min(n - 1, Math.floor(((x - caja.left) / caja.width) * cols)));
  };
  const alTeclear = (i: number) => (e: KeyboardEvent<HTMLButtonElement>) => {
    const j = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : -1;
    if (j < 0 || j > n - 1) return;
    e.preventDefault();
    setFijado(j);
    setMostrado(j);
    botones.current[j]?.focus();
  };

  if (n === 0) return null;
  const lento = entro ? { duration: 0.5, ease: EXPO } : { duration: 0.6, ease: EXPO, delay: 0.3 };
  const nombreMes = (mes: string) => formatearMes(mes);

  return (
    <>
      <header className="mb-3.5 flex min-h-8 flex-wrap items-center gap-x-2.5 gap-y-1">
        <h2 className="flex items-center gap-1.5 text-base font-semibold">
          Evolución mensual <InfoPunto texto="Gasto, ingreso o balance de cada mes. El balance parte de cero: hacia arriba sobra, hacia abajo falta." etiqueta="Qué muestra la evolución" />
        </h2>
        <div className="ml-auto max-sm:order-3 max-sm:w-full">
          <Segmentado etiqueta="Serie del gráfico" items={SERIES} valor={serie} onCambio={setSerie} />
        </div>
      </header>

      {/* Lectura del mes activo: franja propia sobre el gráfico (reservada, no flota), así nunca tapa barras ni la etiqueta del promedio. */}
      <div className="cb-tip mb-1 rounded-xl px-3 py-2.5 text-sm max-sm:min-h-[136px] sm:min-h-[72px]" aria-hidden="true">
        {punto ? (
          <>
            <p className="mb-1.5 font-semibold">{nombreMes(punto.mes)}</p>
            {punto.tiene_datos ? (
              <dl className="m-0 grid gap-x-6 gap-y-1 sm:grid-cols-3">
                {([['Gasto', punto.gasto], ['Ingreso', punto.ingreso], ['Balance', punto.balance]] as const).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3 sm:block">
                    <dt className="opacity-80">{k}</dt>
                    <dd className="m-0 font-semibold">
                      <Cuenta valor={aNumero(v)} texto={imp(v)} formato={(x) => imp(enteroATexto(x))} duracion={0.4} />
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="opacity-80">Sin datos</p>
            )}
          </>
        ) : null}
      </div>

      <div className="relative pb-8">
        <div className="relative mt-8 h-[238px] max-sm:h-[210px]">
          {/* eje y: cinco líneas discontinuas; las marcas son dibujo, no cifras del usuario */}
          <div className="absolute inset-0" aria-hidden="true">
            {esc.marcas.map((v, i) => (
              <div key={i} className="absolute inset-x-0 h-0 pl-14 max-sm:pl-12" style={{ top: `${posY(v, esc)}%` }}>
                <m.i className="block origin-left border-t border-dashed border-[var(--cb-line-2)]" initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={T({ duration: 0.7, ease: EXPO, delay: 0.1 + i * 0.04 })} />
                <span className="cb-faint absolute -top-2.5 left-0 w-12 text-right text-xs max-sm:w-10">{etiquetaEje(v)}</span>
              </div>
            ))}
          </div>
          {divergente ? <div className="pointer-events-none absolute left-14 right-0 border-t-2 border-[var(--cb-text)] opacity-40 max-sm:left-12" style={{ top: `${cero}%` }} aria-hidden="true" /> : null}

          {prom !== null && evolucion.promedios ? (
            <span className="absolute -top-7 right-0 z-[2] flex items-center gap-1.5 rounded-md bg-[var(--cb-sea-soft)] px-[7px] py-px text-sm font-semibold text-[var(--cb-sea)]" aria-hidden="true">
              <i className="inline-block h-0 w-4 border-t-[1.5px] border-dashed border-current" />
              promedio {imp(evolucion.promedios[serie])}
            </span>
          ) : null}
          {prom !== null && evolucion.promedios ? (
            <m.div
              className="pointer-events-none absolute left-14 right-0 z-[2] h-0 border-t-[1.5px] border-dashed border-[var(--cb-c4)] max-sm:left-12"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1, top: `${posY(prom, esc)}%` }}
              transition={T({ duration: 0.7, ease: EXPO, delay: entro ? 0 : 0.4 })}
              aria-hidden="true"
            >
            </m.div>
          ) : null}

          <div
            ref={columnas}
            role="group"
            aria-label="Evolución mensual. Use las flechas para leer cada mes."
            className="absolute inset-y-0 left-14 right-0 grid max-sm:left-12"
            style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
            onPointerMove={(e) => { if (e.pointerType === 'mouse') { const i = cerca(e.clientX); if (i !== mostrado) setMostrado(i); } }}
            onPointerLeave={(e) => { if (e.pointerType === 'mouse') setMostrado(fijado); }}
          >
            {/* la lente: una barra destacada que se desliza entre meses */}
            <m.div
              className="pointer-events-none absolute inset-y-0 left-0 z-[1] flex justify-center"
              style={{ width: `${100 / cols}%` }}
              initial={{ x: '0%', opacity: 0 }}
              animate={{ x: `${iM * 100}%`, opacity: punto?.tiene_datos ? 1 : 0 }}
              transition={T({ x: lento, opacity: { duration: 0.3, delay: entro ? 0 : 0.35 } })}
              aria-hidden="true"
            >
              <span className="relative h-full w-[min(30px,66%)]">
                <m.span
                  className="cb-lens absolute inset-x-0 rounded-full"
                  initial={{ top: `${cero}%`, height: '0%' }}
                  animate={{ top: `${planoLente.top}%`, height: `${planoLente.alto}%` }}
                  transition={T({ duration: 0.5, ease: EXPO, delay: entro ? 0 : 0.3 })}
                >
                  <m.span key={claveTapa} className="absolute left-1/2 top-[7px] -ml-[5px] h-2.5 w-2.5 rounded-full bg-white shadow-[0_0_0_4px_rgba(255,255,255,.3)]" initial={{ scale: claveTapa ? 1.8 : 1 }} animate={{ scale: 1 }} transition={T({ duration: 0.5, ease: BACK_SUAVE })} />
                </m.span>
              </span>
            </m.div>

            {meses.map((p, i) => {
              const t = planoY(i);
              return (
                <button
                  key={p.mes}
                  ref={(el) => { botones.current[i] = el; }}
                  type="button"
                  tabIndex={i === fijado ? 0 : -1}
                  aria-label={
                    p.tiene_datos
                      ? `${nombreMes(p.mes)}: gasto ${imp(p.gasto)}, ingreso ${imp(p.ingreso)}, balance ${imp(p.balance)}`
                      : `${nombreMes(p.mes)}: sin datos`
                  }
                  aria-pressed={i === fijado}
                  onFocus={() => setMostrado(i)}
                  onBlur={() => setMostrado(fijado)}
                  onClick={() => { setFijado(i); setMostrado(i); setClaveTapa((k) => k + 1); }}
                  onKeyDown={alTeclear(i)}
                  className="group relative flex h-full justify-center rounded-[10px] focus-visible:outline-offset-[-2px]"
                >
                  <span className="relative h-full w-[min(30px,66%)]">
                    {p.tiene_datos ? (
                      <m.span
                        className="cb-hatch absolute inset-x-0 rounded-full"
                        initial={{ top: `${cero}%`, height: '0%' }}
                        animate={{ top: `${t.top}%`, height: `${t.alto}%` }}
                        transition={T({ duration: entro ? 0.5 : 0.7, ease: EXPO, delay: entro ? 0.02 : 0.1 + i * 0.025 })}
                      />
                    ) : (
                      <span className="absolute inset-x-[30%] bottom-0 h-1 rounded-full bg-[var(--cb-line-2)]" aria-hidden="true" />
                    )}
                  </span>
                  <m.span
                    className={`absolute -bottom-[27px] text-xs transition-colors ${i === mostrado ? 'font-semibold' : 'cb-faint'} ${i % 2 === 0 && i !== mostrado ? 'max-sm:hidden' : ''}`}
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={T({ duration: 0.4, delay: 0.2 + i * 0.02 })}
                    aria-hidden="true"
                  >
                    {formatearMesCorto(p.mes)}
                  </m.span>
                </button>
              );
            })}

          </div>
        </div>
        <p className="sr-only" aria-live="polite">
          {punto ? (punto.tiene_datos ? `${nombreMes(punto.mes)}: gasto ${imp(punto.gasto)}, ingreso ${imp(punto.ingreso)}, balance ${imp(punto.balance)}.` : `${nombreMes(punto.mes)}: sin datos.`) : ''}
        </p>
      </div>

      <details className="mt-2 text-sm">
        <summary className="cb-muted inline-flex min-h-11 cursor-pointer items-center font-semibold underline underline-offset-[3px]">Ver como tabla</summary>
        <div className="cb-scroll overflow-x-auto">
          <table className="w-full min-w-[420px] text-left">
            <caption className="sr-only">Gasto, ingreso y balance por mes</caption>
            <thead>
              <tr className="cb-faint">
                <th scope="col" className="py-2 pr-3 font-semibold">Mes</th>
                <th scope="col" className="py-2 pr-3 text-right font-semibold">Gasto</th>
                <th scope="col" className="py-2 pr-3 text-right font-semibold">Ingreso</th>
                <th scope="col" className="py-2 text-right font-semibold">Balance</th>
              </tr>
            </thead>
            <tbody>
              {meses.map((p) => (
                <tr key={p.mes} className="cb-row border-t border-[var(--cb-line)]">
                  <th scope="row" className="py-2 pr-3 font-semibold">{nombreMes(p.mes)}</th>
                  {p.tiene_datos ? (
                    <>
                      <td className="py-2 pr-3 text-right">{imp(p.gasto)}</td>
                      <td className="py-2 pr-3 text-right">{imp(p.ingreso)}</td>
                      <td className="py-2 text-right">{imp(p.balance)}</td>
                    </>
                  ) : (
                    <td colSpan={3} className="cb-faint py-2 text-right">Sin datos</td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          {evolucion.promedios ? (
            <p className="cb-muted mt-2">
              Promedio de {formatearNumero(String(evolucion.promedios.meses_incluidos))} meses completos: gasto {imp(evolucion.promedios.gasto)}, ingreso {imp(evolucion.promedios.ingreso)}, balance {imp(evolucion.promedios.balance)}.
            </p>
          ) : null}
        </div>
      </details>
    </>
  );
}
