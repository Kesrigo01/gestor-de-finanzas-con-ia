/**
 * Composición de muestra del resumen con datos sintéticos (solo desarrollo; la pantalla real es el paso 10a).
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { ArrowRight, Clock } from 'lucide-react';
import { Link } from 'react-router';
import { BarrasLente } from '@/components/graficos/barras-lente';
import { Calendario } from '@/components/graficos/calendario';
import { Dona } from '@/components/graficos/dona';
import { Kpi } from '@/components/graficos/kpi';
import { Medidor } from '@/components/graficos/medidor';
import { MiniAnillo, MiniBarras, MiniLinea } from '@/components/graficos/mini';
import { Boton } from '@/components/ui/boton';
import { Delta } from '@/components/ui/delta';
import { Entrada } from '@/components/ui/entrada';
import { EstadoCarga, EstadoError, EstadoNoDisponible, EstadoVacio } from '@/components/ui/estados';
import { InfoPunto } from '@/components/ui/infopunto';
import { SelectorPaleta } from '@/components/ui/selector-paleta';
import { useToast } from '@/components/ui/toast';
import { aNumero, enteroATexto } from '@/lib/geometria';
import { formatearCOP, formatearNumero, formatearPorcentaje, sentidoDecimal, sinSigno } from '@/lib/formato';
import { usePreferencias } from '@/lib/usePreferencias';
import {
  calendarioMuestra, clasificacionMuestra, distribucionMuestra, evolucionMuestra, presupuestoExcedidoMuestra, presupuestoMuestra, reembolsosMuestra,
} from './datos';

type Estado = 'listo' | 'carga' | 'vacio' | 'error' | 'nodisp';

function Panel({ estado, children }: { estado: Estado; children: React.ReactNode }) {
  if (estado === 'carga') return <EstadoCarga />;
  if (estado === 'vacio') return <EstadoVacio titulo="Sin movimientos este mes" texto="Importe un archivo o agregue un movimiento." enlace={{ href: '/importar', etiqueta: 'Importar movimientos' }} />;
  if (estado === 'error') return <EstadoError mensaje="El servidor no respondió." onReintentar={() => {}} />;
  if (estado === 'nodisp') return <EstadoNoDisponible />;
  return <>{children}</>;
}

function Variacion({ porcentaje, tono, gasto = false }: { porcentaje: string | null; tono: 'bueno' | 'neutro'; gasto?: boolean }) {
  if (porcentaje === null) return <span>Sin base para comparar</span>;
  const s = sentidoDecimal(porcentaje);
  const palabra = s === 'igual' ? 'igual que' : s === 'sube' ? 'más que' : 'menos que';
  return (
    <>
      <Delta texto={formatearPorcentaje(sinSigno(porcentaje), 1)} sentido={s} tono={gasto ? 'neutro' : tono} />
      <span>{palabra} el mes anterior</span>
    </>
  );
}

export default function Tablero({ estado = 'listo', excedido = false }: { estado?: Estado; excedido?: boolean }) {
  const { paleta, cambiarPaleta } = usePreferencias();
  const { avisar, fallar } = useToast();
  const ev = evolucionMuestra.meses;
  const ult = ev[ev.length - 1];
  // nulo = mes sin datos; en la muestra se dibuja como hueco en cero
  const ing = ult?.ingreso ?? '0.00';
  const gas = ult?.gasto ?? '0.00';
  const bal = ult?.balance ?? '0.00';
  const tres = ev.slice(-3).map((p) => aNumero(p.ingreso ?? '0.00'));
  const tresGasto = ev.slice(-6).map((p) => aNumero(p.gasto ?? '0.00'));
  const tresBal = ev.slice(-3).map((p) => aNumero(p.balance ?? '0.00'));
  const cl = clasificacionMuestra;
  const imp0 = (n: number) => formatearCOP(enteroATexto(n), 0);

  return (
    <div className="flex flex-col gap-4">
      <div className="cb-well rounded-2xl p-3 text-sm" role="note">
        <b>Datos de muestra, solo desarrollo.</b> Ninguna cifra es real. Estado de los bloques:{' '}
        {(['listo', 'carga', 'vacio', 'error', 'nodisp'] as const).map((e) => (
          <a key={e} href={`?estado=${e}`} className="mr-2 inline-flex min-h-11 items-center font-semibold underline">{e}</a>
        ))}
        <a href="?excedido=1" className="mr-2 inline-flex min-h-11 items-center font-semibold underline">presupuesto excedido</a>
        <div className="mt-1 flex flex-wrap items-center gap-2">
          <SelectorPaleta valor={paleta} onCambio={cambiarPaleta} />
          <Boton pequeno onClick={() => avisar('Movimiento guardado.')}>Aviso de éxito</Boton>
          <Boton pequeno onClick={() => fallar('No se pudo guardar el movimiento.')}>Aviso de error</Boton>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <p className="cb-faint flex items-center gap-1.5 text-sm"><Clock size={15} aria-hidden="true" />diciembre de 2026, mes en curso (parcial)</p>
        <div className="flex gap-2">
          <Link to="/presupuestos" className="cb-btn">Presupuestos <ArrowRight size={16} aria-hidden="true" /></Link>
        </div>
      </div>

      <div className="@container">
        <div className="grid grid-cols-12 gap-4 max-sm:gap-3">
          <section aria-label="Cifras del mes" className="col-span-12 grid grid-cols-2 gap-4 max-sm:gap-2.5 @[760px]:grid-cols-4">
            {estado !== 'listo' || !ult ? (
              <div className="cb-pane col-span-2 p-5 @[760px]:col-span-4"><Panel estado={estado}>{null}</Panel></div>
            ) : (
              <>
                <Kpi i={0} tono="sky" etiqueta="Ingreso" ayuda="Suma de los ingresos del mes." texto={formatearCOP(ing, 0)} valor={aNumero(ing)} formato={imp0}
                  variacion={<Variacion porcentaje="-56.2" tono="bueno" />} enlace={{ href: '/movimientos', etiqueta: 'Ver movimientos' }}>
                  <MiniBarras valores={tres} />
                </Kpi>
                <Kpi i={1} tono="mint" etiqueta="Gasto neto" ayuda="Gastos del mes menos reembolsos." texto={formatearCOP(gas, 0)} valor={aNumero(gas)} formato={imp0}
                  variacion={<Variacion porcentaje="-16.8" tono="neutro" gasto />} enlace={{ href: '/movimientos', etiqueta: 'Ver movimientos' }}>
                  <MiniLinea valores={tresGasto} />
                </Kpi>
                <Kpi i={2} tono="lemon" etiqueta="Balance" ayuda="Ingreso menos gasto neto del mes." texto={formatearCOP(bal, 0)} valor={aNumero(bal)} formato={imp0}
                  variacion={<Variacion porcentaje={null} tono="bueno" />} enlace={{ href: '/presupuestos', etiqueta: 'Ver presupuestos' }}>
                  <MiniBarras valores={tresBal} />
                </Kpi>
                <Kpi i={3} tono="coral" etiqueta="Por clasificar" ayuda="Movimientos del mes sin categoría." texto={`${formatearNumero(String(cl.pendientes))} pendientes`} valor={cl.pendientes}
                  formato={(n) => `${formatearNumero(enteroATexto(n))} pendientes`}
                  variacion={<span>de {formatearNumero(String(cl.clasificables))} movimientos</span>} enlace={{ href: '/clasificacion', etiqueta: 'Clasificar' }}>
                  <MiniAnillo fraccion={aNumero(cl.porcentaje_clasificado ?? '0.0') / 100} texto={formatearPorcentaje(cl.porcentaje_clasificado ?? '0.0', 0)} />
                </Kpi>
              </>
            )}
          </section>

          <Entrada i={1} etiqueta="Presupuesto usado" className="cb-ocean col-span-12 flex flex-col p-5 max-sm:p-4 @[1100px]:col-span-4">
            <header className="mb-3.5 flex min-h-8 items-center"><h2 className="flex items-center gap-1.5 text-base font-semibold">Presupuesto usado <InfoPunto texto="Gastado entre presupuesto, solo de las categorías con tope. No es una nota financiera." etiqueta="Qué es el presupuesto usado" /></h2></header>
            <Panel estado={estado}><Medidor datos={excedido ? presupuestoExcedidoMuestra : presupuestoMuestra} /></Panel>
          </Entrada>

          <Entrada i={2} etiqueta="Evolución" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-8">
            <Panel estado={estado}><BarrasLente evolucion={evolucionMuestra} /></Panel>
          </Entrada>

          <Entrada i={3} etiqueta="Calendario" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-7">
            <Panel estado={estado}><Calendario datos={calendarioMuestra} /></Panel>
          </Entrada>

          <Entrada i={4} etiqueta="Distribución" className="cb-pane col-span-12 p-5 max-sm:p-4 @[1100px]:col-span-5">
            <Panel estado={estado}><Dona datos={distribucionMuestra} total={ult ? formatearCOP(gas, 0) : ''} reembolsos={reembolsosMuestra} /></Panel>
          </Entrada>

          <Entrada i={5} etiqueta="Real frente a previsto" className="cb-pane col-span-12 p-5 max-sm:p-4">
            <h2 className="mb-2 text-base font-semibold">Real frente a previsto</h2>
            <EstadoNoDisponible texto="La previsión llegará más adelante; hoy solo se muestra el gasto real." />
          </Entrada>
        </div>
      </div>
    </div>
  );
}
