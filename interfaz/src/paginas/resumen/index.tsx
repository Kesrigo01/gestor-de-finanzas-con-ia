import { Clock, Download } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { obtener } from '@/api/cliente';
import type { Calendario as DatosCalendario, Dashboard, Evolucion } from '@/api/tipos';
import { BarrasLente } from '@/components/graficos/barras-lente';
import { Calendario } from '@/components/graficos/calendario';
import { Dona } from '@/components/graficos/dona';
import { Medidor } from '@/components/graficos/medidor';
import { EnTitulo } from '@/components/marco/en-titulo';
import { SelectorMes } from '@/components/marco/selector-mes';
import { Bloque, VacioVista } from '@/components/marco/vista-estado';
import { Entrada } from '@/components/ui/entrada';
import { EstadoCarga, EstadoNoDisponible, EstadoVacio } from '@/components/ui/estados';
import { InfoPunto } from '@/components/ui/infopunto';
import { formatearMes, sentidoDecimal } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import { desdeDoceMeses, mesDeParametro } from '@/lib/resumen-mes';
import { useVista } from '@/lib/resumen-recurso';
import { CategoriasTabla } from './categorias-tabla';
import { Kpis } from './kpis';
import { PresupuestoCategorias } from './presupuesto-categorias';
import { RealPrevistoBloque } from './real-previsto';
import { PanelConsejos, PanelResumenTexto } from './texto-consejos';
import type { RealPrevisto } from './tipos';

const PANEL = 'cb-pane col-span-12 p-5 max-sm:p-4';

function Titulo2({ children, ayuda, etiquetaAyuda }: { children: string; ayuda?: string; etiquetaAyuda?: string }) {
  return (
    <header className="mb-3.5 flex min-h-8 items-center">
      <h2 className="flex items-center gap-1.5 text-base font-semibold">
        {children} {ayuda ? <InfoPunto texto={ayuda} etiqueta={etiquetaAyuda ?? 'Más información'} /> : null}
      </h2>
    </header>
  );
}

/** Resumen del mes (paso 10a): cifras, gráficos y huecos de t5/t6 con datos del servidor; el mes vive en la URL. */
export default function Resumen() {
  const [params, setParams] = useSearchParams();
  const { mes, corregido } = mesDeParametro(params.get('mes'));
  // el aviso se recuerda aunque la URL ya se haya corregido; vale mientras se siga viendo ese mes
  const [mesCorregido] = useState<string | null>(() => (corregido ? mes : null));
  const actual = params.get('mes');

  // el mes de la URL siempre es válido: si falta o no lo es, se reemplaza (sin llamar a la API con él)
  useEffect(() => {
    if (actual !== mes) setParams({ mes }, { replace: true });
  }, [actual, mes, setParams]);

  const dash = useVista(`d:${mes}`, () => obtener<Dashboard>('/dashboard', { mes }), (x) => x.mes === mes);
  const evo = useVista(`e:${mes}`, () => obtener<Evolucion>('/graficos/evolucion', { desde: desdeDoceMeses(mes), hasta: mes }), (x) => x.hasta === mes);
  const cal = useVista(`c:${mes}`, () => obtener<DatosCalendario>('/graficos/calendario', { mes }), (x) => x.mes === mes);
  const rvp = useVista(`r:${mes}`, () => obtener<RealPrevisto>('/graficos/real-vs-previsto', { desde: desdeDoceMeses(mes), hasta: mes }), (x) => x.hasta === mes);

  const d = dash.datos;
  const irA = (m: string) => setParams({ mes: m });

  return (
    <div className="flex flex-col gap-4">
      <p role="status" className="sr-only">{d ? `Mostrando ${formatearMes(mes)}.` : ''}</p>

      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="grid gap-1">
          <h2 className="text-lg font-semibold">{formatearMes(mes)}</h2>
          {d?.parcial ? (
            <p className="cb-faint flex items-center gap-1.5 text-sm">
              <Clock size={15} aria-hidden="true" />
              Mes en curso: las cifras son parciales y se comparan con {formatearMes(d.comparacion.mes_anterior)} completo.
            </p>
          ) : null}
          {mesCorregido === mes ? <p role="status" className="cb-faint text-sm">La dirección traía un mes que no es válido; se muestra el mes en curso.</p> : null}
        </div>
      </div>
      <EnTitulo><SelectorMes mes={mes} onCambio={irA} navegacion /></EnTitulo>
      <div className="flex flex-wrap gap-2">
        <Link to="/importar" className="cb-btn cb-btn-ink"><Download size={16} aria-hidden="true" />Importar movimientos</Link>
        <Link to="/movimientos" className="cb-btn">Ver movimientos</Link>
      </div>

      <div className="@container">
        <div className="grid grid-cols-12 gap-4 max-sm:gap-3">
          <section aria-label="Cifras del mes" className="col-span-12 grid grid-cols-2 gap-4 max-sm:gap-2.5 @[760px]:grid-cols-4">
            {d && d.tiene_datos ? (
              <Kpis d={d} evolucion={evo.datos} mes={mes} />
            ) : (
              <div className="cb-pane col-span-2 p-5 @[760px]:col-span-4">
                <Bloque vista={dash}>
                  {(x) => (
                    <VacioVista
                      titulo={`Sin movimientos en ${formatearMes(x.mes)}`}
                      texto="Importe un archivo CSV o agregue un movimiento a mano para ver las cifras de este mes."
                      acciones={[{ href: '/importar', etiqueta: 'Importar movimientos', principal: true }, { href: '/movimientos', etiqueta: 'Agregar movimiento' }]}
                    />
                  )}
                </Bloque>
              </div>
            )}
          </section>

          <Entrada i={1} etiqueta="Presupuesto usado" className="cb-ocean col-span-12 flex flex-col p-5 max-sm:p-4 @[1100px]:col-span-4">
            <Titulo2 ayuda="Gastado entre presupuesto, solo de las categorías con tope. No es una nota financiera." etiquetaAyuda="Qué es el presupuesto usado">Presupuesto usado</Titulo2>
            <Bloque vista={dash}>{(x) => <Medidor datos={x.presupuesto_total ?? null} mes={mes} />}</Bloque>
          </Entrada>

          <Entrada i={2} etiqueta="Evolución" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-8">
            <Bloque vista={evo} alto={300}>
              {(x) => (x.meses.some((p) => p.tiene_datos)
                ? <BarrasLente key={mes} evolucion={x} />
                : <><Titulo2>Evolución mensual</Titulo2><EstadoVacio titulo="Aún no hay movimientos en estos meses" texto="Los meses sin movimientos quedan vacíos, no en cero." /></>)}
            </Bloque>
          </Entrada>

          <Entrada i={3} etiqueta="Calendario" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-7">
            <Bloque vista={cal} alto={260}>
              {(x) => (sentidoDecimal(x.maximo) === 'igual'
                ? <><Titulo2>Gasto por día</Titulo2><EstadoVacio titulo="Sin gasto por día este mes" texto="No hay gasto neto positivo en ningún día de este mes." /></>
                : <Calendario datos={x} />)}
            </Bloque>
          </Entrada>

          <Entrada i={4} etiqueta="Distribución" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-5">
            <Bloque vista={dash} alto={260}>
              {(x) => (
                <Dona
                  datos={x.distribucion}
                  total={copExacto(x.gasto)}
                  reembolsos={x.categorias.filter((c) => sentidoDecimal(c.gasto) === 'baja').map((c) => ({ nombre: c.nombre, gasto: c.gasto }))}
                />
              )}
            </Bloque>
          </Entrada>

          <Entrada i={5} etiqueta="Presupuesto por categoría" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-6">
            <Titulo2>Presupuesto por categoría</Titulo2>
            <Bloque vista={dash}>{(x) => <PresupuestoCategorias lineas={x.presupuestos} mes={mes} />}</Bloque>
          </Entrada>

          <Entrada i={6} etiqueta="Categorías del mes" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-6">
            <Titulo2>Gasto por categoría del mes</Titulo2>
            <Bloque vista={dash}>{(x) => <CategoriasTabla categorias={x.categorias} />}</Bloque>
          </Entrada>

          <Entrada i={7} etiqueta="Real frente a previsto" className={PANEL}>
            <Titulo2>Real frente a previsto</Titulo2>
            <Bloque vista={rvp}>{(x) => <RealPrevistoBloque datos={x} />}</Bloque>
          </Entrada>

          <Entrada i={8} etiqueta="Resumen del mes" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-4">
            <Titulo2>Resumen del mes</Titulo2>
            <PanelResumenTexto mes={mes} />
          </Entrada>
          <Entrada i={9} etiqueta="Consejos de ahorro" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-4">
            <Titulo2>Consejos de ahorro</Titulo2>
            <PanelConsejos mes={mes} />
          </Entrada>
          <Entrada i={10} etiqueta="Gasto previsto del próximo mes" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-4">
            <Titulo2>Gasto previsto del próximo mes</Titulo2>
            {d || dash.hayError ? <EstadoNoDisponible texto="La previsión aún no está disponible." /> : <EstadoCarga alto={96} />}
          </Entrada>
        </div>
      </div>
    </div>
  );
}
