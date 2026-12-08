import { Kpi } from '@/components/graficos/kpi';
import { MiniAnillo, MiniBarras, MiniLinea } from '@/components/graficos/mini';
import { aNumero, enteroATexto } from '@/lib/geometria';
import { formatearNumero, formatearPorcentaje } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import type { Dashboard, Evolucion } from '@/api/tipos';
import { Variacion } from './variacion';

type Campo = 'ingreso' | 'gasto' | 'balance';

/** Últimos meses de una serie para el dibujo; sin ningún mes con datos devuelve vacío (hueco). */
function serie(e: Evolucion | null, campo: Campo, n: number): number[] {
  if (!e || !e.meses.some((p) => p.tiene_datos)) return [];
  return e.meses.slice(-n).map((p) => (p.tiene_datos ? aNumero(p[campo]) : 0));
}

const entero = (n: number) => copExacto(`${enteroATexto(n)}.00`);

export function Kpis({ d, evolucion, mes }: { d: Dashboard; evolucion: Evolucion | null; mes: string }) {
  const c = d.comparacion;
  const cl = d.clasificacion;
  const pendientes = cl.pendientes === 1 ? '1 pendiente' : `${formatearNumero(String(cl.pendientes))} pendientes`;
  return (
    <>
      <Kpi i={0} tono="sky" etiqueta="Ingreso" ayuda="Suma de los ingresos del mes." texto={copExacto(d.ingreso)} valor={aNumero(d.ingreso)} formato={entero}
        variacion={<Variacion cmp={c} v={c.ingreso} tono="bueno" />} enlace={{ href: '/movimientos', etiqueta: 'Ver movimientos' }}>
        <MiniBarras valores={serie(evolucion, 'ingreso', 6)} />
      </Kpi>
      <Kpi i={1} tono="mint" etiqueta="Gasto neto" ayuda="Gastos del mes menos reembolsos. Subir no es bueno ni malo: se muestra sin color." texto={copExacto(d.gasto)} valor={aNumero(d.gasto)} formato={entero}
        variacion={<Variacion cmp={c} v={c.gasto} tono="neutro" />} enlace={{ href: '/movimientos', etiqueta: 'Ver movimientos' }}>
        <MiniLinea valores={serie(evolucion, 'gasto', 6)} />
      </Kpi>
      <Kpi i={2} tono="lemon" etiqueta="Balance" ayuda="Ingreso menos gasto neto del mes." texto={copExacto(d.balance)} valor={aNumero(d.balance)} formato={entero}
        variacion={<Variacion cmp={c} v={c.balance} tono="bueno" />} enlace={{ href: `/presupuestos?mes=${mes}`, etiqueta: 'Ver presupuestos' }}>
        <MiniBarras valores={serie(evolucion, 'balance', 6)} />
      </Kpi>
      <Kpi i={3} tono="coral" etiqueta="Por clasificar" ayuda="Gastos e ingresos del mes que aún no tienen categoría." texto={pendientes} valor={cl.pendientes}
        formato={(n) => (n === 1 ? '1 pendiente' : `${formatearNumero(enteroATexto(n))} pendientes`)}
        variacion={<span>de {formatearNumero(String(cl.clasificables))} {cl.clasificables === 1 ? 'movimiento' : 'movimientos'}</span>}
        enlace={{ href: '/clasificacion', etiqueta: 'Clasificar' }}>
        {cl.porcentaje_clasificado !== null && cl.porcentaje_clasificado !== undefined ? (
          <MiniAnillo fraccion={aNumero(cl.porcentaje_clasificado) / 100} texto={formatearPorcentaje(cl.porcentaje_clasificado, 0)} />
        ) : null}
      </Kpi>
    </>
  );
}
