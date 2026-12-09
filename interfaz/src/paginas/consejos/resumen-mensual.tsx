import { useEffect, useState } from 'react';
import { obtener } from '@/api/cliente';
import { EstadoCarga, EstadoError } from '@/components/ui/estados';
import { mensajeError } from '@/api/errores';
import { copExacto } from '@/lib/resumen-formato';
import { formatearPorcentaje, formatearMes } from '@/lib/formato';
import { desescapar } from '@/lib/texto';
import type { ResumenMes } from '@/lib/tipos-api';
import { Generador } from './generador';

const ORIGEN = { ia: 'Redactado con IA', plantilla: 'Plantilla local' } as const;

/** Cifras exactas del servidor (siempre visibles) y el texto del resumen. No calcula nada. */
export function ResumenMensual({ mes }: { mes: string }) {
  const [r, setR] = useState<{ mes: string; datos?: ResumenMes; error?: unknown } | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let vivo = true;
    obtener<ResumenMes>(`/resumenes/${mes}`).then(
      (datos) => { if (vivo) setR({ mes, datos }); },
      (error: unknown) => { if (vivo) setR({ mes, error }); },
    );
    return () => { vivo = false; };
  }, [mes, version]);

  if (!r || r.mes !== mes) return <EstadoCarga alto={120} />;
  if (r.error || !r.datos) return <EstadoError mensaje={mensajeError(r.error)} onReintentar={() => setVersion((v) => v + 1)} />;
  const x = r.datos;
  const d = x.datos;
  const filas: Array<[string, string]> = [['Ingreso', copExacto(d.ingreso)], ['Gasto', copExacto(d.gasto)], ['Balance', copExacto(d.balance)]];
  return (
    <div className="grid gap-3">
      {d.tiene_datos ? (
        <dl data-testid="resumen-cifras" className="m-0 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-3">
          {filas.map(([t, v]) => (
            <div key={t} className="cb-well rounded-2xl px-3.5 py-2.5">
              <dt className="cb-muted text-sm">{t}</dt>
              <dd className="m-0 text-lg font-bold tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>
      ) : <p className="m-0 text-[15px]">{`No hay movimientos en ${formatearMes(mes)}: no hay nada que resumir.`}</p>}
      {d.tiene_datos && d.comparacion.gasto.porcentaje !== null && d.comparacion.gasto.porcentaje !== undefined ? (
        <p className="cb-muted m-0 text-sm">{`Gasto frente a ${formatearMes(d.mes_anterior)}${d.parcial ? ' completo' : ''}: ${formatearPorcentaje(d.comparacion.gasto.porcentaje)} (${copExacto(d.comparacion.gasto.diferencia ?? '0.00')}).`}</p>
      ) : null}
      {x.texto ? (
        <div className="grid gap-1">
          <p data-testid="resumen-texto" className="m-0 text-base">{desescapar(x.texto)}</p>
          <p className="cb-muted m-0 text-sm">{`${x.origen ? ORIGEN[x.origen] : ''}. Las cifras del texto son las de esta tabla.`}</p>
          {x.desactualizado ? <p role="status" className="m-0 text-[15px] font-semibold">Los movimientos cambiaron después de generar este resumen: el texto muestra las cifras anteriores. Vuelva a generarlo.</p> : null}
        </div>
      ) : d.tiene_datos ? <p className="cb-muted m-0 text-[15px]">Aún no se generó el texto de este mes.</p> : null}
      {d.tiene_datos ? <Generador<ResumenMes> base={`/resumenes/${mes}`} nombre="resumen" onGenerado={(n) => setR({ mes, datos: n })} /> : null}
    </div>
  );
}
