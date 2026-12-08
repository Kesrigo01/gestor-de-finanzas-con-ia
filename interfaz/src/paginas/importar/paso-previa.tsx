import { useMemo, useState } from 'react';
import { enviar, llamar, llamarConCabeceras, obtener } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Casilla } from '@/components/ui/casilla';
import { EstadoCarga, EstadoError } from '@/components/ui/estados';
import { Etiqueta } from '@/components/ui/etiqueta';
import { Cabecera, Celda, Cuerpo, Fila, Tabla, Th } from '@/components/ui/tabla';
import { useToast } from '@/components/ui/toast';
import { todas } from '@/lib/lista';
import { useVersionPrivacidad, versionPrivacidad } from '@/lib/privacidad-version';
import { useRecurso } from '@/lib/recurso';
import { fechaSegura, importeMovimiento, plural } from '@/lib/texto';
import type { CategoriasEnvio, Clasificacion, Consumo, Fila as FilaApi, Importacion, Pagina } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { aprobacionDeImportacion, filasParaIA, textosAprobados } from './aprobacion';
import { EnvioIA } from './envio-ia';
import { leerClasificacion } from './resultado';

const ESTADOS: Record<string, string> = { nueva: 'Nueva', duplicada: 'Duplicada', posible_duplicada: 'Posible duplicada', error: 'Con error' };
const ERRORES_FILA: Record<string, string> = {
  fecha_invalida: 'La fecha no coincide con el formato del perfil.',
  fecha_fuera_de_rango: 'La fecha debe estar entre 2000 y 2100.',
  importe_invalido: 'El importe no se pudo leer.',
  descripcion_vacia: 'La descripción está vacía.',
  descripcion_larga: 'La descripción supera 300 caracteres.',
  importe_cero: 'El importe es cero.',
};

export interface Confirmada {
  nuevas: number;
  duplicadas: number;
  clasificacion: Clasificacion | null;
}

interface Props {
  importacion: Importacion;
  /** Estado de la IA; null si no se pudo consultar (entonces no se ofrece ningún envío). */
  ia: Consumo | null;
  onConfirmada: (r: Confirmada) => void;
  onDescartada: () => void;
}

const celdaImporte = (f: FilaApi) => (f.importe === null ? '—' : importeMovimiento(f.importe));
const celdaFecha = (f: FilaApi) => (f.fecha ? fechaSegura(f.fecha) : '—');

export function PasoPrevia({ importacion: imp, ia, onConfirmada, onDescartada }: Props) {
  const base = useRecurso(`previa-${imp.id}`, () =>
    Promise.all([
      todas<FilaApi>(`/importaciones/${imp.id}/filas`, { estado: 'posible_duplicada' }), // todas las páginas
      todas<FilaApi>(`/importaciones/${imp.id}/filas`, { estado: 'error' }),
      obtener<Pagina<FilaApi>>(`/importaciones/${imp.id}/filas`, { limite: 50 }),
    ]),
  );
  const quiereIA = ia?.ia_habilitada === true && ia.estado === 'activa' && imp.nuevas > 0;
  const iaDatos = useRecurso(`ia-${imp.id}-${quiereIA}`, async () => {
    if (!quiereIA) return null;
    const [filas, categorias] = await Promise.all([todas<FilaApi>(`/importaciones/${imp.id}/filas`), obtener<CategoriasEnvio>('/clasificacion/categorias-envio')]);
    return { filas: filasParaIA(filas), categorias };
  });

  if (base.estado === 'error') return <EstadoError mensaje={mensajeError(base.error)} onReintentar={base.reintentar} />;
  if (base.estado === 'cargando' || !base.datos) return <EstadoCarga etiqueta="Cargando la previa…" />;
  return <Contenido imp={imp} ia={ia} dudosas={base.datos[0]} errores={base.datos[1]} primeras={base.datos[2]} iaDatos={iaDatos} onConfirmada={onConfirmada} onDescartada={onDescartada} />;
}

interface ContenidoProps {
  imp: Importacion;
  ia: Consumo | null;
  dudosas: FilaApi[];
  errores: FilaApi[];
  primeras: Pagina<FilaApi>;
  iaDatos: ReturnType<typeof useRecurso<{ filas: ReturnType<typeof filasParaIA>; categorias: CategoriasEnvio } | null>>;
  onConfirmada: (r: Confirmada) => void;
  onDescartada: () => void;
}

function Contenido({ imp, ia, dudosas, errores, primeras, iaDatos, onConfirmada, onDescartada }: ContenidoProps) {
  const toast = useToast();
  const acciones = useAcciones();
  const [decisiones, setDecisiones] = useState<Record<number, string>>(() =>
    Object.fromEntries(dudosas.map((f) => [f.numero, f.accion === 'vincular' && !f.candidata ? '' : (f.accion ?? '')])),
  );
  const [aceptar, setAceptar] = useState(false);
  const [marcadas, setMarcadas] = useState<ReadonlySet<number>>(new Set());
  const [falla, setFalla] = useState('');
  const [versionInicial] = useState(versionPrivacidad);
  const versionActual = useVersionPrivacidad();
  const privacidadCambio = versionActual !== versionInicial;

  const quiereIA = ia?.ia_habilitada === true && ia.estado === 'activa' && imp.nuevas > 0;
  const pendientes = dudosas.filter((f) => !decisiones[f.numero]).length;
  const datosIA = !privacidadCambio && iaDatos.estado === 'listo' ? iaDatos.datos : null;
  const hayEnvio = datosIA !== null && datosIA.filas.length > 0;
  const aprobados = useMemo(() => (hayEnvio ? textosAprobados(datosIA.filas, marcadas) : []), [hayEnvio, datosIA, marcadas]);

  let motivo = '';
  if (pendientes) motivo = `Falta decidir ${plural(pendientes, 'posible duplicado', 'posibles duplicados')}.`;
  else if (errores.length > 0 && !aceptar) motivo = 'Marque que acepta omitir las filas con error para continuar.';

  async function decidir(f: FilaApi, accion: string) {
    if (!accion) return;
    setDecisiones((d) => ({ ...d, [f.numero]: accion }));
    await acciones.ejecutar(`fila:${f.numero}`, async () => {
      try {
        await enviar('PATCH', `/importaciones/${imp.id}/filas/${f.numero}`, { accion });
      } catch (e) {
        setDecisiones((d) => ({ ...d, [f.numero]: '' }));
        toast.fallar(mensajeError(e));
      }
    });
  }

  async function confirmar() {
    setFalla('');
    await acciones.ejecutar('confirmar', async () => {
      try {
        const aprobacion = datosIA ? aprobacionDeImportacion(datosIA.filas, marcadas, datosIA.categorias.categorias) : {};
        const { cuerpo, cabeceras } = await llamarConCabeceras<{ nuevas: number; duplicadas: number }>('POST', `/importaciones/${imp.id}/confirmar`, {
          json: { aceptar_errores: aceptar, ...aprobacion },
        });
        onConfirmada({ nuevas: cuerpo.nuevas, duplicadas: cuerpo.duplicadas, clasificacion: leerClasificacion(cabeceras.get('X-Clasificacion')) });
      } catch (e) {
        setFalla(mensajeError(e));
      }
    });
  }

  async function descartar() {
    await acciones.ejecutar('descartar', async () => {
      try {
        await llamar('DELETE', `/importaciones/${imp.id}`);
        toast.avisar('La previa se descartó. No se guardó ningún movimiento.');
        onDescartada();
      } catch (e) {
        toast.fallar(mensajeError(e));
      }
    });
  }

  const conteos: Array<[string, number]> = [
    ['Filas leídas', imp.total], ['Nuevas', imp.nuevas], ['Duplicadas', imp.duplicadas], ['Con error', imp.errores], ['Por decidir', imp.posibles_duplicadas ?? 0],
  ];
  const ocupadoConfirmar = acciones.ocupada('confirmar');
  return (
    <div className="grid gap-5">
      <dl data-testid="conteos" aria-label="Resumen de la previa" className="m-0 grid grid-cols-[repeat(auto-fit,minmax(8.5rem,1fr))] gap-3">
        {conteos.map(([t, v]) => (
          <div key={t} className="cb-well rounded-2xl px-3.5 py-2.5">
            <dt className="cb-muted text-sm">{t}</dt>
            <dd className="m-0 text-xl font-bold tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>

      {dudosas.length ? (
        <section aria-labelledby="dud-t" className="grid gap-2">
          <h3 id="dud-t" className="m-0 text-base font-bold">Posibles duplicados: decida qué hacer</h3>
          <p className="cb-muted m-0 text-[15px]">Coinciden en cuenta e importe, con fecha cercana, con un movimiento que ya existe.</p>
          <Tabla titulo="Posibles duplicados">
            <Cabecera><Th>Fila</Th><Th>Fecha</Th><Th>Descripción</Th><Th num>Importe</Th><Th>Movimiento existente</Th><Th>Decisión</Th></Cabecera>
            <Cuerpo>
              {dudosas.map((f) => (
                <Fila key={f.numero}>
                  <Celda etiqueta="Fila">{f.numero}</Celda>
                  <Celda etiqueta="Fecha">{celdaFecha(f)}</Celda>
                  <Celda etiqueta="Descripción">{f.descripcion ?? ''}</Celda>
                  <Celda etiqueta="Importe" num>{celdaImporte(f)}</Celda>
                  <Celda etiqueta="Movimiento existente">
                    {f.candidata ? `${fechaSegura(f.candidata.fecha)} · ${f.candidata.descripcion} · ${importeMovimiento(f.candidata.importe)}` : 'El movimiento existente fue anulado: ya no se puede vincular.'}
                  </Celda>
                  <Celda etiqueta="Decisión">
                    <select
                      className="cb-input"
                      aria-label={`Decisión para la fila ${f.numero}`}
                      value={decisiones[f.numero] ?? ''}
                      disabled={acciones.ocupada(`fila:${f.numero}`)}
                      onChange={(e) => void decidir(f, e.target.value)}
                    >
                      <option value="">Elija…</option>
                      <option value="importar">Importar igualmente</option>
                      <option value="omitir">Omitir</option>
                      {f.candidata ? <option value="vincular">Vincular al movimiento existente</option> : null /* anulado: no se ofrece */}
                    </select>
                  </Celda>
                </Fila>
              ))}
            </Cuerpo>
          </Tabla>
        </section>
      ) : null}

      {errores.length ? (
        <section aria-labelledby="err-t" className="grid gap-2">
          <h3 id="err-t" className="m-0 text-base font-bold">Filas con error</h3>
          <Tabla titulo="Filas con error">
            <Cabecera><Th>Fila</Th><Th>Problema</Th></Cabecera>
            <Cuerpo>
              {errores.map((f) => (
                <Fila key={f.numero}>
                  <Celda etiqueta="Fila">{f.numero}</Celda>
                  <Celda etiqueta="Problema">{(f.error_codigo && ERRORES_FILA[f.error_codigo]) || `Fila no válida (${f.error_codigo ?? 'sin código'})`}</Celda>
                </Fila>
              ))}
            </Cuerpo>
          </Tabla>
          <Casilla checked={aceptar} onChange={(e) => setAceptar(e.target.checked)}>Acepto omitir las filas con error</Casilla>
        </section>
      ) : null}

      <section aria-labelledby="filas-t" className="grid gap-2">
        <h3 id="filas-t" className="m-0 text-base font-bold">Filas de la previa</h3>
        <Tabla titulo="Filas de la previa">
          <Cabecera><Th>Fila</Th><Th>Fecha</Th><Th>Descripción</Th><Th num>Importe</Th><Th>Estado</Th></Cabecera>
          <Cuerpo>
            {primeras.items.map((f) => (
              <Fila key={f.numero}>
                <Celda etiqueta="Fila">{f.numero}</Celda>
                <Celda etiqueta="Fecha">{celdaFecha(f)}</Celda>
                <Celda etiqueta="Descripción">{f.descripcion ?? ''}</Celda>
                <Celda etiqueta="Importe" num>{celdaImporte(f)}</Celda>
                <Celda etiqueta="Estado"><Etiqueta tono={f.estado === 'error' ? 'error' : f.estado === 'nueva' ? 'suave' : 'aviso'}>{ESTADOS[f.estado] ?? f.estado}</Etiqueta></Celda>
              </Fila>
            ))}
          </Cuerpo>
        </Tabla>
        {primeras.siguiente ? <p className="cb-muted m-0 text-sm">{`Se muestran las primeras 50 de ${imp.total} filas.`}</p> : null}
      </section>

      {privacidadCambio ? (
        <p role="alert" className="m-0 text-[15px] font-semibold">Las palabras ocultas cambiaron: los textos de esta previa ya no valen. Se confirmará sin enviar nada a la IA; descarte la previa y vuelva a cargar el archivo si quiere revisarlos otra vez.</p>
      ) : ia === null ? (
        <p role="status" className="cb-muted m-0 text-[15px]">No se pudo comprobar el estado de la IA: la importación se confirmará sin enviar nada a la IA.</p>
      ) : ia.ia_habilitada && ia.estado !== 'activa' ? (
        <p role="status" className="cb-muted m-0 text-[15px]">La IA no está disponible ahora ({ia.estado === 'tope_agotado' ? 'tope mensual agotado' : 'bloqueada'}): la importación se confirmará sin enviar nada a la IA.</p>
      ) : iaDatos.estado === 'error' && quiereIA ? (
        <EstadoError mensaje={`No se pudieron preparar los textos para la IA (${mensajeError(iaDatos.error)}). Sin ellos no se envía nada.`} onReintentar={iaDatos.reintentar} />
      ) : quiereIA && iaDatos.estado === 'cargando' ? (
        <EstadoCarga etiqueta="Preparando los textos para la IA…" alto={80} />
      ) : hayEnvio ? (
        <EnvioIA
          filas={datosIA.filas}
          categorias={datosIA.categorias}
          marcadas={marcadas}
          aprobados={aprobados.length}
          onMarcar={(n, m) => setMarcadas((s) => { const x = new Set(s); if (m) x.add(n); else x.delete(n); return x; })}
          onTodas={(m) => setMarcadas(m ? new Set(datosIA.filas.map((f) => f.numero)) : new Set())}
        />
      ) : null}

      {motivo ? <p role="status" data-testid="motivo-confirmar" className="m-0 text-[15px] font-semibold">{motivo}</p> : null}
      {falla ? <p role="alert" className="m-0 text-sm font-semibold text-[var(--cb-down)]">{falla}</p> : null}
      <div className="flex flex-wrap gap-2">
        <Boton variante="tinta" disabled={Boolean(motivo) || ocupadoConfirmar} aria-busy={ocupadoConfirmar || undefined} onClick={() => void confirmar()}>
          {aprobados.length ? `Confirmar y enviar ${plural(aprobados.length, 'texto', 'textos')} a la IA` : 'Confirmar importación'}
        </Boton>
        <Boton disabled={acciones.ocupada('descartar') || ocupadoConfirmar} onClick={() => void descartar()}>Descartar</Boton>
      </div>
    </div>
  );
}
