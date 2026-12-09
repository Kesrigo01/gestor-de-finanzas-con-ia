import { Hourglass, TriangleAlert } from 'lucide-react';
import { useState } from 'react';
import { enviar, obtener } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Celda, CeldaTitulo, Fila, Tabla } from '@/components/marco/tabla';
import { Bloque } from '@/components/marco/vista-estado';
import { Boton } from '@/components/ui/boton';
import { InfoPunto } from '@/components/ui/infopunto';
import { formatearFechaHora, formatearMes } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import { sumarMeses } from '@/lib/resumen-mes';
import { useVista } from '@/lib/resumen-recurso';
import type { FilaPrediccion, PrediccionMes } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';

export const METODOS: Record<FilaPrediccion['metodo'], string> = {
  sin_datos: 'Sin datos',
  promedio_simple: 'Promedio simple',
  recurrentes_promedio: 'Cargos recurrentes y promedio de 3 meses',
  suavizado_exponencial: 'Suavizado exponencial',
  suma_categorias: 'Suma de las categorías',
};

const ESTADOS: Record<PrediccionMes['estado'], string> = {
  sin_generar: '',
  vigente: '',
  desactualizado: 'Desactualizada: los movimientos cambiaron desde que se generó. Vuelva a generarla.',
  congelado: 'Congelada: el mes ya empezó, así que esta previsión no cambia y se compara con el gasto real más abajo.',
};

const rango = (f: FilaPrediccion) => (f.minimo !== null && f.maximo !== null ? `${copExacto(f.minimo)} a ${copExacto(f.maximo)}` : 'Sin rango');
const coma = (x: string) => x.replace('.', ',');

function Maes({ f }: { f: FilaPrediccion }) {
  if (f.mae_modelo === null || f.mae_base === null) {
    return <p className="cb-muted m-0">Sin evaluar: hacen falta al menos 4 meses de historia para medir el error.</p>;
  }
  return (
    <dl className="m-0 grid gap-x-6 gap-y-1 sm:grid-cols-2">
      <div><dt className="cb-faint">Error medio del método usado (MAE)</dt><dd data-testid="mae-modelo" className="m-0 font-semibold">{copExacto(f.mae_modelo)}</dd></div>
      <div><dt className="cb-faint">Error medio del promedio simple (base)</dt><dd data-testid="mae-base" className="m-0 font-semibold">{copExacto(f.mae_base)}</dd></div>
    </dl>
  );
}

function Detalle({ f }: { f: FilaPrediccion }) {
  const partes: string[] = [];
  if (f.detalle.alfa) partes.push(`alfa ${coma(f.detalle.alfa)}`);
  if (f.detalle.recurrentes.length > 0) partes.push(`incluye ${f.detalle.recurrentes.map((r) => `${r.comercio} (${copExacto(r.valor)})`).join(', ')}`);
  return partes.length > 0 ? <span className="cb-faint block text-xs">{partes.join(' · ')}</span> : null;
}

function Contenido({ x, onGenerar, ocupado, error }: { x: PrediccionMes; onGenerar: () => void; ocupado: boolean; error: string | null }) {
  const t = x.total;
  const boton = x.generable ? (
    <Boton variante="tinta" disabled={ocupado} onClick={onGenerar}>{t ? 'Volver a generar previsión' : 'Generar previsión'}</Boton>
  ) : null;
  return (
    <div className="grid gap-3 text-sm">
      <p className="cb-faint m-0" data-testid="prediccion-mes">Previsión para {formatearMes(x.mes)}</p>
      {!t ? (
        <>
          <p className="cb-muted m-0">{x.generable ? 'Aún no se generó la previsión de este mes. Se calcula con sus movimientos, sin usar IA.' : 'No se generó una previsión para este mes.'}</p>
        </>
      ) : t.valor === null ? (
        <>
          {t.advertencias.map((a) => <p key={a.codigo} className="m-0 flex items-start gap-2"><TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden="true" />{a.mensaje}</p>)}
        </>
      ) : (
        <>
          <div>
            <p data-testid="prediccion-total" className="m-0 text-2xl font-semibold">{copExacto(t.valor)}</p>
            <p data-testid="prediccion-rango" className="cb-muted m-0">Rango probable: {rango(t)}. <InfoPunto texto="Rango empírico a partir de los errores de meses anteriores. No es una garantía: el gasto real puede quedar fuera." etiqueta="Qué es el rango" /></p>
          </div>
          <dl className="m-0 grid gap-x-6 gap-y-1 sm:grid-cols-2">
            <div><dt className="cb-faint">Método</dt><dd data-testid="prediccion-metodo" className="m-0 font-semibold">{METODOS[t.metodo]}</dd></div>
            <div><dt className="cb-faint">Meses de historia</dt><dd data-testid="prediccion-historia" className="m-0 font-semibold">{t.meses_historia}</dd></div>
          </dl>
          <Maes f={t} />
          <p className="cb-faint m-0">Error medio: lo que en promedio se equivocó cada método al predecir meses anteriores con solo lo que se sabía entonces. <InfoPunto texto="El promedio simple es la vara de medir: un método solo se usa si no lo hace peor." etiqueta="Qué es el MAE" /></p>
          {t.advertencias.length > 0 ? (
            <section aria-label="Avisos de la previsión" className="grid gap-1">
              {t.advertencias.map((a) => <p key={a.codigo} data-testid="prediccion-aviso" className="m-0 flex items-start gap-2"><TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden="true" />{a.mensaje}</p>)}
            </section>
          ) : null}
          {x.categorias.length > 0 ? (
            <Tabla titulo="Previsión por categoría" columnas={[{ titulo: 'Categoría' }, { titulo: 'Previsto', numerica: true }, { titulo: 'Rango', numerica: true }, { titulo: 'Método' }]}>
              {x.categorias.map((c) => (
                <Fila key={c.categoria_id ?? 'sin'}>
                  <CeldaTitulo>{c.categoria_nombre ?? 'Categoría'}</CeldaTitulo>
                  <Celda etiqueta="Previsto" numerica>{c.valor === null ? '—' : copExacto(c.valor)}</Celda>
                  <Celda etiqueta="Rango" numerica>{rango(c)}</Celda>
                  <Celda etiqueta="Método">{METODOS[c.metodo]}<Detalle f={c} /></Celda>
                </Fila>
              ))}
            </Tabla>
          ) : null}
        </>
      )}
      {x.estado !== 'sin_generar' && ESTADOS[x.estado] ? <p role="status" className="m-0 flex items-start gap-2 font-semibold"><Hourglass size={16} className="mt-0.5 shrink-0" aria-hidden="true" />{ESTADOS[x.estado]}</p> : null}
      {x.generada_en ? <p className="cb-faint m-0">Generada el {formatearFechaHora(x.generada_en)}.</p> : null}
      {error ? <p role="alert" className="m-0 font-semibold">{error}</p> : null}
      {boton}
    </div>
  );
}

/** Previsión del mes siguiente al que se ve: lo guardado, con rango, método, avisos y los dos MAE. Generar no usa IA. */
export function PanelPrediccion({ mes }: { mes: string }) {
  const objetivo = sumarMeses(mes, 1);
  const acciones = useAcciones();
  const v = useVista(`pr:${objetivo}`, () => obtener<PrediccionMes>(`/predicciones/${objetivo}`), (x) => x.mes === objetivo);
  const [generada, setGenerada] = useState<PrediccionMes | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState('');

  async function generar() {
    await acciones.ejecutar('generar', async () => {
      setError(null);
      setAviso('');
      try {
        setGenerada(await enviar<PrediccionMes>('POST', `/predicciones/${objetivo}/generar`));
        setAviso(`Previsión de ${formatearMes(objetivo)} generada.`);
      } catch (e) {
        setError(mensajeError(e));
      }
    });
  }

  const vigente = generada && generada.mes === objetivo ? generada : null;
  return (
    <>
      <p role="status" className="sr-only">{aviso}</p>
      <Bloque vista={v} alto={140}>
        {(x) => <Contenido x={vigente ?? x} onGenerar={() => void generar()} ocupado={acciones.ocupada('generar')} error={error} />}
      </Bloque>
    </>
  );
}
