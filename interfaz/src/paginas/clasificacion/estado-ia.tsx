import { EstadoCarga, EstadoError } from '@/components/ui/estados';
import { mensajeError } from '@/api/errores';
import { formatearNumero } from '@/lib/formato';
import type { EstadoRecurso } from '@/lib/recurso';
import type { Consumo } from '@/lib/tipos-api';
import { formatearUSD } from '@/lib/usd';
import { esDecimal } from '@/lib/formato';

export const MOTIVOS: Record<string, string> = {
  ia_apagada: 'La IA está apagada (es lo normal). Todo funciona con reglas. Para usarla, ponga IA_HABILITADA=true y su clave en el archivo .env y reinicie la aplicación.',
  tope_cero: 'El tope mensual es 0: la IA está desactivada.',
  sin_precio: 'El modelo configurado no tiene precio registrado: la IA está desactivada.',
  sin_clave: 'Falta la clave del proveedor (ANTHROPIC_API_KEY en .env): la IA está desactivada.',
  sobrecosto: 'Una llamada costó más de lo reservado, así que la IA quedó bloqueada este mes. Revise el consumo en la consola del proveedor.',
  tope_agotado: 'Se agotó el tope mensual. Lo ambiguo queda sin categoría y puede usar reglas; no hay cola ni gasto automático al cambiar de mes.',
};
export const ESTADOS_IA: Record<Consumo['estado'], string> = { deshabilitada: 'Deshabilitada', activa: 'Activa', tope_agotado: 'Tope agotado', bloqueada: 'Bloqueada' };

/** Porcentaje que ya trae el servidor (número): solo se formatea. */
export const porcentajeUsado = (n: number): string => (esDecimal(String(n)) ? formatearNumero(String(n)) : String(n));

type Props = Pick<EstadoRecurso<Consumo>, 'estado' | 'datos' | 'error'> & { onReintentar: () => void };

/** Estado y consumo de la IA, de solo lectura. */
export function EstadoIA({ estado, datos: d, error, onReintentar }: Props) {
  if (estado === 'error') return <EstadoError mensaje={mensajeError(error)} onReintentar={onReintentar} />;
  if (!d) return <EstadoCarga etiqueta="Cargando el estado de la IA…" alto={80} />;
  const pct = porcentajeUsado(d.porcentaje_usado);
  const filas: Array<[string, string]> = [
    ['Estado', ESTADOS_IA[d.estado]], ['Tope del mes', formatearUSD(d.tope_usd)], ['Gastado', formatearUSD(d.gastado_usd)],
    ['Reservado en curso', formatearUSD(d.reservado_usd)], ['Disponible', formatearUSD(d.disponible_usd)],
  ];
  return (
    <div className="grid gap-3" aria-busy={estado === 'cargando' || undefined}>
      <dl data-testid="ia-estado" className="m-0 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-3">
        {filas.map(([t, v]) => (
          <div key={t} className="cb-well rounded-2xl px-3.5 py-2.5">
            <dt className="cb-muted text-sm">{t}</dt>
            <dd className="m-0 text-lg font-bold">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="m-0 flex flex-wrap items-center gap-2 text-[15px]">
        <label htmlFor="ia-uso">{`Uso del tope: ${pct} %`}</label>
        <progress id="ia-uso" max={100} value={Math.min(100, d.porcentaje_usado)} aria-valuetext={`${pct} % del tope`} className="h-3 w-48 max-w-full">{`${pct} %`}</progress>
      </p>
      {d.aviso_80 && d.estado === 'activa' ? <p role="status" className="m-0 text-[15px] font-semibold">{`Ya usó el ${pct} % del tope mensual de la IA.`}</p> : null}
      {d.motivo ? <p role={d.estado === 'bloqueada' ? 'alert' : 'status'} className="m-0 text-[15px] font-semibold">{MOTIVOS[d.motivo] ?? d.motivo}</p> : null}
      <p className="cb-muted m-0 text-sm">{`Modelo: ${d.modelo}. El tope es del mes calendario (hora de Bogotá) y solo cuenta lo que se gasta desde esta aplicación.`}</p>
    </div>
  );
}
