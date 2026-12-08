import { useSearchParams } from 'react-router';
import type { components } from '@/api/esquema.gen';
import { SelectorMes } from '@/components/marco/selector-mes';
import { Bloque, VacioVista } from '@/components/marco/vista-estado';
import { Entrada } from '@/components/ui/entrada';
import { formatearMes } from '@/lib/formato';
import { todas } from '@/lib/lista-completa';
import { mesDeParametro } from '@/lib/resumen-mes';
import { useVista } from '@/lib/resumen-recurso';
import { useEffect } from 'react';
import { TablaPresupuestos } from './tabla';

type Categoria = components['schemas']['CategoriaOut'];
type Presupuesto = components['schemas']['PresupuestoOut'];

interface Datos {
  mes: string;
  categorias: Categoria[];
  importes: Map<string, string>;
}

/** Presupuesto por categoría de gasto y mes (paso 10b). El mes vive en la URL (`?mes=`). */
export default function Presupuestos() {
  const [params, setParams] = useSearchParams();
  const { mes } = mesDeParametro(params.get('mes'));
  const actual = params.get('mes');
  useEffect(() => {
    if (actual !== mes) setParams({ mes }, { replace: true });
  }, [actual, mes, setParams]);

  const vista = useVista<Datos>(
    `presupuestos:${mes}`,
    async () => {
      const [categorias, pres] = await Promise.all([todas<Categoria>('/categorias'), todas<Presupuesto>('/presupuestos', { mes })]);
      return { mes, categorias, importes: new Map(pres.map((p) => [p.categoria_id, p.importe])) };
    },
    (x) => x.mes === mes,
  );

  return (
    <div className="flex flex-col gap-4">
      <p role="status" className="sr-only">{vista.datos ? `Presupuestos de ${formatearMes(mes)} cargados.` : ''}</p>
      <Entrada i={0} etiqueta="Mes" className="cb-pane grid gap-2 p-5 max-sm:p-4">
        <SelectorMes mes={mes} onCambio={(m) => setParams({ mes: m })} navegacion />
        <p className="cb-faint text-sm">
          Solo las categorías de gasto tienen presupuesto; también se listan las desactivadas que ya tienen uno. Importe en COP, con punto decimal.
        </p>
      </Entrada>
      <Entrada i={1} etiqueta="Presupuesto por categoría" className="cb-pane p-5 max-sm:p-4">
        <Bloque vista={vista}>
          {(d) => {
            // activas de gasto, y también las desactivadas que ya tienen presupuesto este mes
            const gasto = d.categorias.filter((c) => c.naturaleza === 'gasto' && (c.activa || d.importes.has(c.id)));
            if (gasto.length === 0) {
              return (
                <VacioVista
                  titulo="No hay categorías de gasto activas"
                  texto="Cree o active una categoría de gasto para fijarle presupuesto."
                  acciones={[{ href: '/categorias', etiqueta: 'Ir a categorías', principal: true }]}
                />
              );
            }
            return <TablaPresupuestos mes={d.mes} categorias={gasto} importes={d.importes} />;
          }}
        </Bloque>
      </Entrada>
    </div>
  );
}
