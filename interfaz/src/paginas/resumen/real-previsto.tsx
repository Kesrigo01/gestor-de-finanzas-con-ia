import { EstadoNoDisponible } from '@/components/ui/estados';
import { Celda, CeldaTitulo, Fila, Tabla } from '@/components/marco/tabla';
import { aNumero, escala, etiquetaEje, posY, tramo } from '@/lib/geometria';
import { formatearMes, formatearMesCorto } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import type { RealPrevisto } from './tipos';

type Punto = RealPrevisto['meses'][number];

/** Gráfico decorativo (aria-hidden): la tabla de abajo es su equivalente accesible. Las posiciones son dibujo, no cifras. */
function Grafico({ meses }: { meses: readonly Punto[] }) {
  const valores = meses.flatMap((m) => [m.tiene_datos ? aNumero(m.real) : 0, aNumero(m.previsto_maximo), aNumero(m.previsto)]);
  const esc = escala(valores);
  const n = Math.max(1, meses.length);
  return (
    <div className="relative mt-2 pb-8" data-testid="grafico-real-previsto" aria-hidden="true">
      <div className="relative h-[200px] max-sm:h-[170px]">
        {esc.marcas.map((v, i) => (
          <div key={i} className="absolute inset-x-0 h-0 pl-14 max-sm:pl-12" style={{ top: `${posY(v, esc)}%` }}>
            <i className="block border-t border-dashed border-[var(--cb-line-2)]" />
            <span className="cb-faint absolute -top-2.5 left-0 w-12 text-right text-xs max-sm:w-10">{etiquetaEje(v)}</span>
          </div>
        ))}
        <div className="absolute inset-y-0 left-14 right-0 grid max-sm:left-12" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}>
          {meses.map((m, i) => {
            const real = m.tiene_datos ? aNumero(m.real) : 0;
            const tieneP = m.previsto !== null && m.previsto !== undefined;
            return (
              <div key={m.mes} className="relative flex h-full justify-center gap-[3px]">
                <span className="relative h-full w-[min(14px,32%)]">
                  {m.tiene_datos ? <span data-parcial={m.parcial ? 'true' : undefined} className={`absolute inset-x-0 rounded-t-md ${m.parcial ? 'border-2 border-dashed border-[var(--cb-text)] bg-transparent' : 'cb-hatch'}`} style={{ top: `${tramo(real, esc).top}%`, height: `${tramo(real, esc).alto}%` }} /> : <span className="absolute inset-x-[30%] bottom-0 h-1 rounded-full bg-[var(--cb-line-2)]" />}
                </span>
                <span className="relative h-full w-[min(14px,32%)]">
                  {tieneP ? (
                    <>
                      <span className="absolute left-1/2 w-0.5 -translate-x-1/2 bg-[var(--cb-sea)]" style={{ top: `${posY(aNumero(m.previsto_maximo), esc)}%`, bottom: `${100 - posY(aNumero(m.previsto_minimo), esc)}%` }} />
                      <span className="absolute inset-x-0 h-[3px] rounded-full bg-[var(--cb-sea)]" style={{ top: `${posY(aNumero(m.previsto), esc)}%` }} />
                    </>
                  ) : null}
                </span>
                <span className={`cb-faint absolute -bottom-[27px] text-xs ${i % 2 === 0 ? 'max-sm:hidden' : ''}`}>{formatearMesCorto(m.mes)}</span>
              </div>
            );
          })}
        </div>
      </div>
      <p className="cb-faint mt-9 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
        <span className="inline-flex items-center gap-1.5"><i className="cb-hatch inline-block h-3 w-3 rounded-sm" />Gasto real</span>
        <span className="inline-flex items-center gap-1.5"><i className="inline-block h-3 w-0.5 bg-[var(--cb-sea)]" />Previsto y su rango</span>
        {meses.some((m) => m.parcial) ? <span className="inline-flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm border-2 border-dashed border-[var(--cb-text)]" />Mes en curso (gasto parcial)</span> : null}
      </p>
    </div>
  );
}

/** Real frente a previsto. Solo los meses ya empezados tienen previsto (congelado); el del mes siguiente está en su tarjeta. */
export function RealPrevistoBloque({ datos }: { datos: RealPrevisto }) {
  const hay = datos.meses.some((m) => m.tiene_datos);
  const hayPrevisto = datos.previsto_estado === 'disponible';
  return (
    <>
      {hayPrevisto ? <Grafico meses={datos.meses} /> : (
        <EstadoNoDisponible texto="Aún no hay meses con previsión guardada. La previsión del mes siguiente se congela cuando ese mes empieza; desde entonces se compara aquí con el gasto real." />
      )}
      {hay || hayPrevisto ? (
        <Tabla titulo={hayPrevisto ? 'Gasto real frente a previsto por mes' : 'Gasto real; previsto aún no disponible'} columnas={[{ titulo: 'Mes' }, { titulo: 'Gasto real', numerica: true }, { titulo: 'Previsto', numerica: true }, { titulo: 'Rango previsto', numerica: true }]}>
          {datos.meses.map((m) => (
            <Fila key={m.mes}>
              <CeldaTitulo>{formatearMes(m.mes)}{m.parcial ? ' (en curso)' : ''}</CeldaTitulo>
              <Celda etiqueta="Gasto real" numerica>{m.tiene_datos && m.real !== null ? copExacto(m.real) : 'Sin datos'}</Celda>
              <Celda etiqueta="Previsto" numerica>{m.previsto ? copExacto(m.previsto) : 'Aún no disponible'}</Celda>
              <Celda etiqueta="Rango previsto" numerica>{m.previsto && m.previsto_minimo && m.previsto_maximo ? `${copExacto(m.previsto_minimo)} a ${copExacto(m.previsto_maximo)}` : '—'}</Celda>
            </Fila>
          ))}
        </Tabla>
      ) : (
        <p className="cb-muted mt-2 text-sm">Aún no hay gasto en estos meses.</p>
      )}
    </>
  );
}
