import { VacioVista } from '@/components/marco/vista-estado';
import { Celda, CeldaTitulo, Fila, Tabla } from '@/components/marco/tabla';
import { formatearPorcentaje } from '@/lib/formato';
import { aNumero } from '@/lib/geometria';
import { copExacto } from '@/lib/resumen-formato';
import type { LineaPresupuesto } from '@/api/tipos';

/** Ancho de la barra: dibujo (0–100), no una cifra del usuario. */
function ancho(p: LineaPresupuesto): number {
  const tope = aNumero(p.presupuesto);
  if (!(tope > 0)) return 0;
  return Math.min(100, Math.max(0, (aNumero(p.gastado) / tope) * 100));
}

export function PresupuestoCategorias({ lineas, mes }: { lineas: readonly LineaPresupuesto[]; mes: string }) {
  if (lineas.length === 0) {
    return (
      <VacioVista nivel={3} titulo="Sin presupuestos para este mes" texto="Fije un tope a una categoría de gasto para ver cuánto lleva usado." acciones={[{ href: `/presupuestos?mes=${mes}`, etiqueta: 'Definir presupuestos', principal: true }]} />
    );
  }
  return (
    <>
      <ul className="m-0 grid list-none gap-4 p-0">
        {lineas.map((p) => {
          const uso = p.porcentaje_usado === null ? 'sin tope' : formatearPorcentaje(p.porcentaje_usado, 1);
          const resumen = `${copExacto(p.gastado)} de ${copExacto(p.presupuesto)} · ${uso}`;
          return (
            <li key={p.categoria_id} className="grid gap-1.5">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                <strong className="text-base font-semibold">{p.nombre}</strong>
                <span className="text-sm">{p.excedido ? <b className="text-[var(--cb-down)]">Superado</b> : <span className="cb-muted">Restan {copExacto(p.restante)}</span>}</span>
              </div>
              <p className="cb-muted text-sm">{resumen}</p>
              {p.porcentaje_usado === null ? null : (
                <div
                  className="cb-barra"
                  role="progressbar"
                  aria-label={`Uso del presupuesto de ${p.nombre}`}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.round(ancho(p))}
                  aria-valuetext={`${resumen}${p.excedido ? ', superado' : ''}`}
                >
                  <i className={p.excedido ? 'is-excedido' : ''} style={{ width: `${ancho(p)}%` }} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <details className="mt-3 text-sm">
        <summary className="cb-muted inline-flex min-h-11 cursor-pointer items-center font-semibold underline underline-offset-[3px]">Ver como tabla</summary>
        <Tabla titulo="Presupuesto por categoría" columnas={[{ titulo: 'Categoría' }, { titulo: 'Presupuesto', numerica: true }, { titulo: 'Gastado', numerica: true }, { titulo: 'Restante', numerica: true }, { titulo: 'Estado' }]}>
          {lineas.map((p) => (
            <Fila key={p.categoria_id}>
              <CeldaTitulo>{p.nombre}</CeldaTitulo>
              <Celda etiqueta="Presupuesto" numerica>{copExacto(p.presupuesto)}</Celda>
              <Celda etiqueta="Gastado" numerica>{copExacto(p.gastado)}</Celda>
              <Celda etiqueta="Restante" numerica>{copExacto(p.restante)}</Celda>
              <Celda etiqueta="Estado">{p.excedido ? 'Superado' : 'Dentro del presupuesto'}</Celda>
            </Fila>
          ))}
        </Tabla>
      </details>
    </>
  );
}
