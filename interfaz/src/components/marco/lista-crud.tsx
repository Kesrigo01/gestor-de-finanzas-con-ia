import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { enviar } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Bloque, VacioVista } from '@/components/marco/vista-estado';
import { Celda, CeldaTitulo, Fila, Tabla } from '@/components/marco/tabla';
import { Boton } from '@/components/ui/boton';
import { Campo } from '@/components/ui/campo';
import { Entrada } from '@/components/ui/entrada';
import { Hoja } from '@/components/ui/hoja';
import { useToast } from '@/components/ui/toast';
import { todas } from '@/lib/lista-completa';
import { useVista } from '@/lib/resumen-recurso';

export interface ItemCrud {
  id: string;
  nombre: string;
  activa: boolean;
}

interface Opcion { valor: string; etiqueta: string }

export interface ConfigCrud<T extends ItemCrud> {
  ruta: string;
  /** «la cuenta», «la categoría»: va en etiquetas y avisos. */
  singular: string;
  /** «cuenta»: título del diálogo «Renombrar cuenta», botón «Crear cuenta». */
  sustantivo: string;
  etiquetaNombre: string;
  etiquetaBoton: string;
  selector: { etiqueta: string; opciones: readonly Opcion[] };
  campoSelector: string;
  vacio: { titulo: string; texto: string };
  columnas: ReadonlyArray<{ titulo: string }>;
  celdas: (i: T) => ReadonlyArray<{ etiqueta: string; texto: string }>;
}

type Foco = { id: string; accion: 'renombrar' | 'alternar' } | 'alta';

/**
 * Listado con alta, renombrado y activación (cuentas y categorías). Paridad con la interfaz
 * actual: validación junto al campo, duplicados, bloqueo mientras se guarda, foco al volver y
 * respuestas antiguas descartadas (`useVista`).
 */
export function ListaCrud<T extends ItemCrud>({ config }: { config: ConfigCrud<T> }) {
  const { avisar, fallar } = useToast();
  const vista = useVista<T[]>(`lista:${config.ruta}`, () => todas<T>(config.ruta), () => true);
  const foco = useRef<Foco | null>(null);
  const entradaNombre = useRef<HTMLInputElement>(null);
  const cuerpo = useRef<HTMLDivElement>(null);

  const [nombre, setNombre] = useState('');
  const [tipo, setTipo] = useState(config.selector.opciones[0]?.valor ?? '');
  const [errorNombre, setErrorNombre] = useState<string | null>(null);
  const [errorGeneral, setErrorGeneral] = useState<string | null>(null);
  const [creando, setCreando] = useState(false);
  const [ocupados, setOcupados] = useState<ReadonlySet<string>>(new Set());
  const [editando, setEditando] = useState<T | null>(null);

  // Foco tras recargar: el mismo botón (o el campo de alta) en vez de perderlo con el re-render.
  const listo = !vista.cargando && vista.datos !== null;
  useEffect(() => {
    if (!listo || foco.current === null) return;
    const f = foco.current;
    foco.current = null;
    const el = f === 'alta' ? entradaNombre.current : cuerpo.current?.querySelector<HTMLElement>(`[data-id="${f.id}"][data-accion="${f.accion}"]`) ?? entradaNombre.current;
    el?.focus();
  }, [listo, vista.datos]);
  useEffect(() => {
    if (vista.hayError) foco.current = null;
  }, [vista.hayError]);

  const marcar = (id: string, on: boolean) =>
    setOcupados((s) => {
      const n = new Set(s);
      if (on) n.add(id);
      else n.delete(id);
      return n;
    });

  async function alternar(i: T) {
    marcar(i.id, true);
    try {
      await enviar('PATCH', `${config.ruta}/${i.id}`, { activa: !i.activa });
      avisar(i.activa ? 'Desactivada.' : 'Activada.');
      foco.current = { id: i.id, accion: 'alternar' };
      vista.reintentar();
    } catch (e) {
      fallar(mensajeError(e));
    } finally {
      marcar(i.id, false);
    }
  }

  async function crear(ev: FormEvent) {
    ev.preventDefault();
    if (creando) return;
    const limpio = nombre.trim();
    setErrorNombre(null);
    setErrorGeneral(null);
    if (!limpio) {
      setErrorNombre('Escriba un nombre.');
      entradaNombre.current?.focus();
      return;
    }
    setCreando(true);
    try {
      await enviar('POST', config.ruta, { nombre: limpio, [config.campoSelector]: tipo });
      setNombre('');
      foco.current = 'alta';
      avisar(`Se creó ${config.singular} «${limpio}».`);
      vista.reintentar();
    } catch (e) {
      const codigo = typeof e === 'object' && e !== null && 'codigo' in e ? (e as { codigo: string }).codigo : '';
      if (codigo === 'nombre_duplicado' || codigo === 'conflicto') setErrorNombre('Ya existe una con ese nombre.');
      else setErrorGeneral(mensajeError(e));
    } finally {
      setCreando(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Entrada i={0} etiqueta={`Nueva ${config.sustantivo}`} className="cb-pane p-5 max-sm:p-4">
        <form noValidate onSubmit={(e) => void crear(e)} aria-label={`Nueva ${config.sustantivo}`} className="grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] sm:items-start">
          <Campo etiqueta={config.etiquetaNombre} error={errorNombre}>
            <input ref={entradaNombre} type="text" maxLength={80} required className="cb-input" value={nombre} onChange={(e) => setNombre(e.target.value)} />
          </Campo>
          <Campo etiqueta={config.selector.etiqueta}>
            <select className="cb-input" value={tipo} onChange={(e) => setTipo(e.target.value)}>
              {config.selector.opciones.map((o) => <option key={o.valor} value={o.valor}>{o.etiqueta}</option>)}
            </select>
          </Campo>
          <div className="sm:pt-[29px]">
            <Boton type="submit" variante="tinta" aria-disabled={creando} className="max-sm:w-full">{config.etiquetaBoton}</Boton>
          </div>
        </form>
        {errorGeneral ? <p role="alert" className="mt-2 text-sm font-semibold text-[var(--cb-down)]">{errorGeneral}</p> : null}
      </Entrada>

      <Entrada i={1} etiqueta="Listado" className="cb-pane p-5 max-sm:p-4">
        <Bloque vista={vista}>
          {(items) => (items.length === 0 ? (
            <VacioVista titulo={config.vacio.titulo} texto={config.vacio.texto} />
          ) : (
            <div ref={cuerpo}>
              <Tabla titulo={config.sustantivo[0]?.toUpperCase() + config.sustantivo.slice(1) + 's'} columnas={[...config.columnas, { titulo: 'Acciones' }]}>
                {items.map((i) => {
                  const [primera, ...resto] = config.celdas(i);
                  return (
                    <Fila key={i.id}>
                      <CeldaTitulo>{primera?.texto}</CeldaTitulo>
                      {resto.map((c) => <Celda key={c.etiqueta} etiqueta={c.etiqueta}>{c.texto}</Celda>)}
                      <Celda etiqueta="Acciones">
                        <div className="flex flex-wrap justify-end gap-2">
                          <Boton pequeno data-id={i.id} data-accion="renombrar" aria-label={`Renombrar ${config.singular} «${i.nombre}»`} onClick={() => setEditando(i)}>Renombrar</Boton>
                          <Boton pequeno data-id={i.id} data-accion="alternar" aria-disabled={ocupados.has(i.id)} aria-label={`${i.activa ? 'Desactivar' : 'Activar'} ${config.singular} «${i.nombre}»`} onClick={() => { if (!ocupados.has(i.id)) void alternar(i); }}>
                            {i.activa ? 'Desactivar' : 'Activar'}
                          </Boton>
                        </div>
                      </Celda>
                    </Fila>
                  );
                })}
              </Tabla>
            </div>
          ))}
        </Bloque>
      </Entrada>

      <Hoja abierta={editando !== null} onCerrar={() => setEditando(null)} titulo={`Renombrar ${config.sustantivo}`}>
        {editando ? (
          <Renombrar
            key={editando.id}
            ruta={config.ruta}
            item={editando}
            onGuardado={() => {
              foco.current = { id: editando.id, accion: 'renombrar' };
              setEditando(null);
              avisar('Nombre actualizado.');
              vista.reintentar();
            }}
            onCancelar={() => setEditando(null)}
          />
        ) : null}
      </Hoja>
    </div>
  );
}

function Renombrar({ ruta, item, onGuardado, onCancelar }: { ruta: string; item: ItemCrud; onGuardado: () => void; onCancelar: () => void }): ReactNode {
  const [nombre, setNombre] = useState(item.nombre);
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const campo = useRef<HTMLInputElement>(null);

  // el diálogo se abre en el mismo ciclo: el foco va al campo en el siguiente cuadro
  useEffect(() => {
    const id = window.requestAnimationFrame(() => campo.current?.focus());
    return () => window.cancelAnimationFrame(id);
  }, []);

  async function guardar(ev: FormEvent) {
    ev.preventDefault();
    if (guardando) return;
    const limpio = nombre.trim();
    setError(null);
    if (!limpio) {
      setError('Escriba un nombre.');
      campo.current?.focus();
      return;
    }
    setGuardando(true);
    try {
      await enviar('PATCH', `${ruta}/${item.id}`, { nombre: limpio });
      onGuardado();
    } catch (e) {
      setError(mensajeError(e));
      setGuardando(false);
    }
  }

  return (
    <form noValidate onSubmit={(e) => void guardar(e)} className="grid gap-3 p-2.5 pt-1">
      <Campo etiqueta="Nombre" error={error}>
        <input ref={campo} type="text" maxLength={80} required className="cb-input" value={nombre} onChange={(e) => setNombre(e.target.value)} />
      </Campo>
      <div className="flex flex-wrap gap-2">
        <Boton type="submit" variante="tinta" aria-disabled={guardando}>Guardar</Boton>
        <Boton onClick={onCancelar}>Cancelar</Boton>
      </div>
    </form>
  );
}
