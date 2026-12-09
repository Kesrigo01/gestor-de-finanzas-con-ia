import { copExacto } from '@/lib/resumen-formato';
import { formatearMes, formatearPorcentaje } from '@/lib/formato';
import type { EvidenciaConsejo } from '@/lib/tipos-api';

type Valor = EvidenciaConsejo['valores'][number];
const mostrar = (v: Valor): string => (v.tipo === 'dinero' ? copExacto(v.valor) : v.tipo === 'porcentaje' ? formatearPorcentaje(v.valor) : v.valor);

/** Evidencia siempre visible: periodo, valores, fórmula, umbral y los movimientos que lo sustentan. Solo da formato. */
export function Evidencia({ e }: { e: EvidenciaConsejo }) {
  const base = e.periodo_base?.map(formatearMes).join(', ');
  return (
    <div data-testid="evidencia" className="cb-well grid gap-2 rounded-2xl p-3 text-sm">
      <h4 className="m-0 text-sm font-bold">Evidencia</h4>
      <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        <dt className="cb-muted">Periodo</dt>
        <dd className="m-0">{formatearMes(e.periodo)}{base ? ` (base: ${base})` : ''}</dd>
        {e.valores.map((v) => (<><dt key={`t${v.clave}`} className="cb-muted">{v.etiqueta}</dt><dd key={`d${v.clave}`} className="m-0 tabular-nums">{mostrar(v)}</dd></>))}
        {e.detalle.map((v) => (<><dt key={`t${v.clave}`} className="cb-muted">{v.etiqueta}</dt><dd key={`d${v.clave}`} className="m-0 tabular-nums">{mostrar(v)}</dd></>))}
        <dt className="cb-muted">Fórmula</dt>
        <dd className="m-0">{e.formula}</dd>
        <dt className="cb-muted">Umbral</dt>
        <dd className="m-0">{e.umbral}</dd>
        <dt className="cb-muted">{`Movimientos (${e.transacciones_total})`}</dt>
        <dd className="m-0 grid gap-0.5">
          {e.transacciones.map((id) => <code key={id} className="break-all text-xs">{id}</code>)}
          {e.transacciones_total > e.transacciones.length ? <span>{`y ${e.transacciones_total - e.transacciones.length} más`}</span> : null}
        </dd>
      </dl>
    </div>
  );
}
