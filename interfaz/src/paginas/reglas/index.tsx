import { useEffect, useRef, useState, type FormEvent } from 'react';
import { enviar } from '@/api/cliente';
import { ErrorApi, mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Campo } from '@/components/ui/campo';
import { Casilla } from '@/components/ui/casilla';
import { Confirmacion } from '@/components/ui/confirmacion';
import { Entrada } from '@/components/ui/entrada';
import { EstadoCarga, EstadoError, EstadoVacio } from '@/components/ui/estados';
import { Etiqueta } from '@/components/ui/etiqueta';
import { Cabecera, Celda, Cuerpo, Fila, Tabla, Th } from '@/components/ui/tabla';
import { useToast } from '@/components/ui/toast';
import { todas } from '@/lib/lista';
import { useRecurso } from '@/lib/recurso';
import { plural } from '@/lib/texto';
import type { Categoria, Regla, TipoPatron } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { useFoco } from '@/lib/useFoco';

const TIPOS: Record<TipoPatron, string> = { exacto: 'Exacto', prefijo: 'Empieza con', contiene: 'Contiene' };
const ORDEN_TIPO: Record<TipoPatron, number> = { exacto: 0, prefijo: 1, contiene: 2 };
const ORIGENES: Record<Regla['origen'], string> = { usuario: 'Creada por usted', correccion: 'De una corrección' };
const CAMPO_DE_CODIGO: Record<string, 'patron' | 'cat'> = { regla_duplicada: 'patron', patron_invalido: 'patron', categoria_inactiva: 'cat' };

/** Mismo orden de precedencia que aplica el servidor (arquitectura §6). */
export function precedencia(a: Regla, b: Regla): number {
  return (a.origen === 'correccion' ? 0 : 1) - (b.origen === 'correccion' ? 0 : 1)
    || ORDEN_TIPO[a.tipo_patron] - ORDEN_TIPO[b.tipo_patron]
    || a.prioridad - b.prioridad
    || b.patron.length - a.patron.length
    || (a.id < b.id ? -1 : 1);
}

const FORM_INICIAL = { patron: '', tipo: 'contiene' as TipoPatron, cat: '', prio: '100', aplicar: true };

export default function Reglas() {
  const [recarga, setRecarga] = useState(0);
  const datos = useRecurso(`reglas-${recarga}`, () => Promise.all([todas<Regla>('/reglas'), todas<Categoria>('/categorias')]));
  const zona = useRef<HTMLDivElement>(null);
  const pedirFoco = useFoco(zona, datos.estado === 'listo');
  const toast = useToast();
  const acciones = useAcciones();
  const [f, setF] = useState(FORM_INICIAL);
  const [errores, setErrores] = useState<{ patron?: string; cat?: string }>({});
  const [general, setGeneral] = useState('');
  const [intento, setIntento] = useState(0);
  const [borrando, setBorrando] = useState<Regla | null>(null);
  const formulario = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (intento > 0) formulario.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [intento]);

  const reglas = datos.datos ? [...datos.datos[0]].sort(precedencia) : [];
  const categorias = datos.datos?.[1] ?? [];
  const nombreCategoria = (id: string) => categorias.find((c) => c.id === id)?.nombre ?? '(categoría desconocida)';
  const recargar = () => setRecarga((r) => r + 1);

  async function crear(ev: FormEvent) {
    ev.preventDefault();
    setGeneral('');
    const e: typeof errores = {};
    if (!f.patron.trim()) e.patron = 'Escriba el texto a buscar.';
    if (!f.cat) e.cat = 'Elija una categoría.';
    setErrores(e);
    if (e.patron || e.cat) {
      setIntento((n) => n + 1);
      return;
    }
    await acciones.ejecutar('crear', async () => {
      try {
        const r = await enviar<Regla>('POST', '/reglas', {
          patron: f.patron.trim(), tipo_patron: f.tipo, categoria_id: f.cat, prioridad: Number(f.prio) || 0, aplicar_pendientes: f.aplicar,
        });
        setF(FORM_INICIAL);
        toast.avisar(r.aplicadas ? `Regla creada. Clasificó ${plural(r.aplicadas, 'movimiento', 'movimientos')}.` : 'Regla creada.');
        pedirFoco(`[data-id="${r.id}"][data-accion="alternar"]`, '[data-campo="patron"]');
        recargar();
      } catch (err) {
        const campo = err instanceof ErrorApi ? CAMPO_DE_CODIGO[err.codigo] : undefined;
        if (campo) {
          setErrores({ [campo]: mensajeError(err) });
          setIntento((n) => n + 1);
        } else {
          setGeneral(mensajeError(err));
        }
      }
    });
  }

  async function alternar(r: Regla) {
    await acciones.ejecutar(`alternar:${r.id}`, async () => {
      try {
        await enviar('PATCH', `/reglas/${r.id}`, { activa: !r.activa });
        toast.avisar(r.activa ? 'Regla desactivada.' : 'Regla activada.');
        pedirFoco(`[data-id="${r.id}"][data-accion="alternar"]`);
        recargar();
      } catch (err) {
        toast.fallar(mensajeError(err));
        pedirFoco(`[data-id="${r.id}"][data-accion="alternar"]`);
      }
    });
  }

  async function eliminar() {
    const r = borrando;
    if (!r) return;
    await acciones.ejecutar('eliminar', async () => {
      try {
        await enviar('DELETE', `/reglas/${r.id}`);
        pedirFoco('[data-accion="alternar"]', '[data-campo="patron"]');
        setBorrando(null);
        toast.avisar('Regla eliminada.');
        recargar();
      } catch (err) {
        setBorrando(null);
        toast.fallar(mensajeError(err));
      }
    });
  }

  const activas = categorias.filter((c) => c.activa);
  return (
    <Entrada className="cb-pane grid gap-4 p-5 max-sm:p-4" etiqueta="Reglas de clasificación">
      <div ref={zona} className="grid gap-4">
        <p className="cb-muted m-0 text-[15px]">
          Una regla asigna una categoría cuando la descripción del movimiento coincide con un texto. Gana la primera que coincida: primero las que nacen de sus correcciones, luego «exacto», «prefijo» y
          «contiene», y después la prioridad menor (0 es la más alta) y el texto más largo. La categoría que usted elige a mano nunca se cambia sola.
        </p>
        {datos.estado === 'error' && !datos.datos ? (
          <EstadoError mensaje={mensajeError(datos.error)} onReintentar={datos.reintentar} />
        ) : !datos.datos ? (
          <EstadoCarga etiqueta="Cargando reglas…" />
        ) : (
          <>
            <form ref={formulario} onSubmit={(ev) => void crear(ev)} noValidate aria-label="Nueva regla" className="grid grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] items-start gap-3">
              <Campo etiqueta="Texto a buscar" pista="Sin tildes ni mayúsculas; los números de 4 o más cifras se ignoran." error={errores.patron}>
                <input type="text" data-campo="patron" className="cb-input" maxLength={160} required value={f.patron} onChange={(e) => setF({ ...f, patron: e.target.value })} />
              </Campo>
              <Campo etiqueta="Cómo coincide">
                <select className="cb-input" value={f.tipo} onChange={(e) => setF({ ...f, tipo: e.target.value as TipoPatron })}>
                  <option value="contiene">Contiene el texto</option>
                  <option value="prefijo">Empieza con el texto</option>
                  <option value="exacto">Es exactamente el texto</option>
                </select>
              </Campo>
              <Campo etiqueta="Categoría" error={errores.cat}>
                <select className="cb-input" required value={f.cat} onChange={(e) => setF({ ...f, cat: e.target.value })}>
                  <option value="">Elija una categoría</option>
                  {activas.map((c) => <option key={c.id} value={c.id}>{`${c.nombre} (${c.naturaleza === 'gasto' ? 'gasto' : 'ingreso'})`}</option>)}
                </select>
              </Campo>
              <Campo etiqueta="Prioridad">
                <input type="number" className="cb-input" min={0} max={10000} value={f.prio} onChange={(e) => setF({ ...f, prio: e.target.value })} />
              </Campo>
              <Casilla checked={f.aplicar} onChange={(e) => setF({ ...f, aplicar: e.target.checked })} className="self-center">Aplicar a los movimientos sin categoría</Casilla>
              <div className="self-end"><Boton type="submit" variante="tinta" disabled={acciones.ocupada('crear')} aria-busy={acciones.ocupada('crear') || undefined}>Crear regla</Boton></div>
            </form>
            {general ? <p role="alert" className="m-0 text-sm font-semibold text-[var(--cb-down)]">{general}</p> : null}
            {datos.estado === 'error' ? <EstadoError mensaje={mensajeError(datos.error)} onReintentar={datos.reintentar} /> : null}
            <div aria-live="polite" aria-busy={datos.estado === 'cargando' || undefined}>
              {reglas.length === 0 ? (
                <EstadoVacio titulo="Todavía no hay reglas" texto="Cree una arriba, o corrija la categoría de un movimiento y se creará una regla sola." />
              ) : (
                <div className={datos.estado === 'cargando' ? 'opacity-60 transition-opacity' : 'transition-opacity'}>
                  <Tabla titulo="Reglas de clasificación, en orden de precedencia">
                    <Cabecera><Th>Texto</Th><Th>Coincidencia</Th><Th>Categoría</Th><Th>Origen</Th><Th num>Prioridad</Th><Th>Estado</Th><Th>Acciones</Th></Cabecera>
                    <Cuerpo>
                      {reglas.map((r) => (
                        <Fila key={r.id} apagada={!r.activa}>
                          <Celda etiqueta="Texto" fila>{r.patron}</Celda>
                          <Celda etiqueta="Coincidencia">{TIPOS[r.tipo_patron]}</Celda>
                          <Celda etiqueta="Categoría">{nombreCategoria(r.categoria_id)}</Celda>
                          <Celda etiqueta="Origen">{ORIGENES[r.origen]}</Celda>
                          <Celda etiqueta="Prioridad" num>{r.prioridad}</Celda>
                          <Celda etiqueta="Estado"><Etiqueta tono={r.activa ? 'suave' : 'aviso'}>{r.activa ? 'Activa' : 'Inactiva'}</Etiqueta></Celda>
                          <Celda etiqueta="Acciones">
                            <div className="flex flex-wrap gap-2">
                              <Boton
                                pequeno
                                data-id={r.id}
                                data-accion="alternar"
                                disabled={acciones.ocupada(`alternar:${r.id}`)}
                                aria-label={`${r.activa ? 'Desactivar' : 'Activar'} la regla «${r.patron}»`}
                                onClick={() => void alternar(r)}
                              >
                                {r.activa ? 'Desactivar' : 'Activar'}
                              </Boton>
                              <Boton pequeno data-id={r.id} data-accion="eliminar" aria-label={`Eliminar la regla «${r.patron}»`} onClick={() => setBorrando(r)}>Eliminar</Boton>
                            </div>
                          </Celda>
                        </Fila>
                      ))}
                    </Cuerpo>
                  </Tabla>
                </div>
              )}
            </div>
          </>
        )}
      </div>
      <Confirmacion
        abierta={borrando !== null}
        titulo="Eliminar regla"
        pregunta={borrando ? `¿Eliminar la regla «${borrando.patron}»?` : ''}
        detalle="Los movimientos ya clasificados conservan su categoría."
        etiquetaOk="Eliminar"
        etiquetaNo="Conservar"
        ocupado={acciones.ocupada('eliminar')}
        onOk={() => void eliminar()}
        onNo={() => setBorrando(null)}
      />
    </Entrada>
  );
}
