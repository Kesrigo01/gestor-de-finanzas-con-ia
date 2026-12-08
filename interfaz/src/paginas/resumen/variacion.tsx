import { Delta } from '@/components/ui/delta';
import { formatearMes, formatearPorcentaje, sentidoDecimal, sinSigno } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import type { Comparacion, VariacionApi } from './tipos';

/**
 * Comparación con el mes anterior, con los textos de la interfaz actual: sin mes anterior, igual,
 * «X más/menos que» y porcentaje no calculable con base no positiva. El gasto no usa verde/rojo.
 */
export function textoComparacion(cmp: Comparacion, v: VariacionApi): { sentido: 'sube' | 'baja' | 'igual'; texto: string; porcentaje: string | null } | { sinBase: string } {
  const mes = formatearMes(cmp.mes_anterior);
  if (!cmp.anterior_tiene_datos || v.diferencia === null) return { sinBase: `Sin movimientos en ${mes}: no hay con qué comparar.` };
  const sentido = sentidoDecimal(v.diferencia);
  const dir = sentido === 'igual' ? 'Igual que' : `${copExacto(sinSigno(v.diferencia))} ${sentido === 'sube' ? 'más' : 'menos'} que`;
  const base = `${dir} en ${mes}`;
  if (v.porcentaje === null) return { sentido, texto: `${base}; porcentaje no calculable porque la base no es positiva.`, porcentaje: null };
  return { sentido, texto: base, porcentaje: formatearPorcentaje(sinSigno(v.porcentaje), 1) };
}

export function Variacion({ cmp, v, tono }: { cmp: Comparacion; v: VariacionApi; tono: 'bueno' | 'neutro' }) {
  const r = textoComparacion(cmp, v);
  if ('sinBase' in r) return <span>{r.sinBase}</span>;
  return (
    <>
      {r.porcentaje !== null ? <Delta texto={r.porcentaje} sentido={r.sentido} tono={tono} /> : null}
      <span>{r.texto}</span>
    </>
  );
}
