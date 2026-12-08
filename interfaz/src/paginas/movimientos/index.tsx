import { Plus } from 'lucide-react';
import { useCallback, useRef, useState } from 'react';
import { Link } from 'react-router';
import { enviar, obtener } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Casilla } from '@/components/ui/casilla';
import { Confirmacion } from '@/components/ui/confirmacion';
import { Entrada } from '@/components/ui/entrada';
import { EstadoCarga, EstadoError, EstadoVacio } from '@/components/ui/estados';
import { Hoja } from '@/components/ui/hoja';
import { Segmentado } from '@/components/ui/segmentado';
import { Campo } from '@/components/ui/campo';
import { Cuerpo, Cabecera, Celda, Fila, Tabla, Th } from '@/components/ui/tabla';
import { Etiqueta } from '@/components/ui/etiqueta';
import { useToast } from '@/components/ui/toast';
import { todas } from '@/lib/lista';
import { esNegativo, fechaSegura, importeMovimiento, TIPOS_MOVIMIENTO } from '@/lib/texto';
import type { Categoria, Cuenta, Pagina, Transaccion } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { useFoco } from '@/lib/useFoco';
import { useRecurso } from '@/lib/recurso';
import { CeldaCategoria } from './celda-categoria';
import { aParametros, FILTROS_VACIOS, hayFiltros, type Filtros } from './filtros';
import { FormularioMovimiento } from './formulario';

const LIMITE = 25;

type Hoja_ = { modo: 'alta' } | { modo: 'editar'; t: Transaccion } | null;

export default function Movimientos() {
  const refs = useRecurso('referencias', () => Promise.all([todas<Cuenta>('/cuentas'), todas<Categoria>('/categorias')]));
  return (
    <Entrada className="cb-pane grid gap-4 p-5 max-sm:p-4" etiqueta="Movimientos">
      {refs.estado === 'error' ? (
        <EstadoError mensaje={mensajeError(refs.error)} onReintentar={refs.reintentar} />
      ) : refs.estado === 'cargando' || !refs.datos ? (
        <EstadoCarga etiqueta="Cargando movimientos…" />
      ) : (
        <Lista cuentas={refs.datos[0]} categorias={refs.datos[1]} />
      )}
    </Entrada>
  );
}

function Lista({ cuentas, categorias }: { cuentas: Cuenta[]; categorias: Categoria[] }) {
  const toast = useToast();
  const acciones = useAcciones();
  const zona = useRef<HTMLDivElement>(null);
  const cursores = useRef<Array<string | null>>([null]);
  const [borrador, setBorrador] = useState<Filtros>(FILTROS_VACIOS);
  const [aplicados, setAplicados] = useState<Filtros>(FILTROS_VACIOS);
  const [pagina, setPagina] = useState(0);
  const [recarga, setRecarga] = useState(0);
  const [recordar, setRecordar] = useState(true);
  const [hoja, setHoja] = useState<Hoja_>(null);
  const [descartando, setDescartando] = useState(false);
  const [anulando, setAnulando] = useState<Transaccion | null>(null);
  const [local, setLocal] = useState<{ base: unknown; cat: Record<string, string> }>({ base: null, cat: {} });
  const sucio = useRef(false);
  const onSucio = useCallback((s: boolean) => {
    sucio.current = s;
  }, []);

  const clave = JSON.stringify([aplicados, pagina, recarga]);
  const est = useRecurso(clave, async () => {
    let n = pagina;
    const pedir = (i: number) => obtener<Pagina<Transaccion>>('/transacciones', { ...aParametros(aplicados), limite: LIMITE, cursor: cursores.current[i] ?? null });
    let p = await pedir(n);
    while (p.items.length === 0 && n > 0) { // la página quedó vacía (p. ej. tras anular su único movimiento)
      n -= 1;
      p = await pedir(n);
    }
    return { n, p };
  });
  const datos = est.datos;
  const efectiva = datos?.n ?? 0;
  const items = datos?.p.items ?? [];
  const listo = est.estado === 'listo';
  const pedirFoco = useFoco(zona, listo);
  const catLocal = local.base === datos ? local.cat : {};

  const nombreCuenta = (id: string) => cuentas.find((c) => c.id === id)?.nombre ?? '(cuenta desconocida)';
  const recargar = () => setRecarga((r) => r + 1);
  const reiniciar = () => {
    cursores.current = [null];
    setPagina(0);
    recargar();
  };
  const ir = (n: number) => {
    setPagina(n);
    recargar();
  };

  function aplicar(f: Filtros) {
    setAplicados(f);
    reiniciar();
  }

  async function cambiarCategoria(t: Transaccion, categoriaId: string) {
    setLocal({ base: datos, cat: { ...catLocal, [t.id]: categoriaId } });
    await acciones.ejecutar(`cat:${t.id}`, async () => {
      try {
        const r = await enviar<Transaccion>('PATCH', `/transacciones/${t.id}`, { categoria_id: categoriaId || null, recordar });
        toast.avisar(recordar && r.categoria_id ? 'Categoría actualizada. Se recordará para movimientos parecidos.' : 'Categoría actualizada.');
        pedirFoco(`[data-cat="${t.id}"]`);
        recargar(); // la regla creada pudo clasificar otros movimientos de la página
      } catch (e) {
        setLocal((l) => {
          return { base: l.base, cat: Object.fromEntries(Object.entries(l.cat).filter(([id]) => id !== t.id)) };
        });
        toast.fallar(mensajeError(e));
        pedirFoco(`[data-cat="${t.id}"]`);
      }
    });
  }

  async function aceptarSugerencia(t: Transaccion) {
    await acciones.ejecutar(`sug:${t.id}`, async () => {
      try {
        await enviar('POST', `/transacciones/${t.id}/sugerencia/aceptar`, { recordar });
        toast.avisar('Sugerencia aceptada.');
        pedirFoco(`[data-cat="${t.id}"]`);
        recargar();
      } catch (e) {
        toast.fallar(mensajeError(e));
      }
    });
  }

  async function anular() {
    const t = anulando;
    if (!t) return;
    await acciones.ejecutar('anular', async () => {
      try {
        await enviar('DELETE', `/transacciones/${t.id}`);
        pedirFoco('[data-accion="editar"]', '#nuevo-movimiento');
        setAnulando(null);
        toast.avisar('Movimiento anulado.');
        recargar();
      } catch (e) {
        setAnulando(null);
        toast.fallar(mensajeError(e));
      }
    });
  }

  const cerrarHoja = () => {
    if (!hoja) return;
    // si el navegador ya cerró el diálogo por su cuenta (cierre sin «cancel»), solo queda sincronizar el estado
    if (!zona.current?.querySelector('dialog[open]')) {
      forzarCierre();
      return;
    }
    if (sucio.current) {
      setDescartando(true); // con borrador: se pregunta antes de perder lo escrito
      return;
    }
    forzarCierre();
  };
  const forzarCierre = () => {
    setDescartando(false);
    setHoja(null);
  };

  const hay = hayFiltros(aplicados);
  return (
    <div ref={zona} className="grid gap-4">
      <div className="grid gap-2">
        <p className="cb-muted m-0 text-[15px]">Importe en pesos colombianos (COP). Negativo = sale, positivo = entra.</p>
        <Casilla checked={recordar} onChange={(e) => setRecordar(e.target.checked)} aria-describedby="ayuda-recordar">Recordar mis correcciones de categoría</Casilla>
        <p id="ayuda-recordar" className="cb-muted m-0 text-sm">Al cambiar una categoría se crea una regla para movimientos parecidos (futuros y pendientes). Las reglas se ven en «Reglas».</p>
        <div className="flex flex-wrap gap-2">
          <Boton id="nuevo-movimiento" variante="tinta" onClick={() => { setDescartando(false); setHoja({ modo: 'alta' }); }}>
            <Plus size={16} aria-hidden="true" />Agregar movimiento
          </Boton>
          <Link to="/importar" className="cb-btn">Importar CSV</Link>
        </div>
      </div>

      <form
        aria-label="Filtros"
        className="grid grid-cols-[repeat(auto-fit,minmax(11rem,1fr))] items-end gap-3"
        onSubmit={(e) => { e.preventDefault(); aplicar(borrador); }}
      >
        <Campo etiqueta="Desde"><input type="date" className="cb-input" value={borrador.desde} onChange={(e) => setBorrador({ ...borrador, desde: e.target.value })} /></Campo>
        <Campo etiqueta="Hasta"><input type="date" className="cb-input" value={borrador.hasta} onChange={(e) => setBorrador({ ...borrador, hasta: e.target.value })} /></Campo>
        <Campo etiqueta="Cuenta">
          <select className="cb-input" value={borrador.cuenta_id} onChange={(e) => setBorrador({ ...borrador, cuenta_id: e.target.value })}>
            <option value="">Todas</option>
            {cuentas.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select>
        </Campo>
        <Campo etiqueta="Categoría">
          <select className="cb-input" value={borrador.categoria_id} onChange={(e) => setBorrador({ ...borrador, categoria_id: e.target.value })}>
            <option value="">Todas</option>
            {categorias.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select>
        </Campo>
        <Campo etiqueta="Texto en la descripción">
          <input type="search" className="cb-input" maxLength={100} value={borrador.texto} onChange={(e) => setBorrador({ ...borrador, texto: e.target.value })} />
        </Campo>
        <div className="grid gap-1 sm:col-span-2">
          <Segmentado
            etiqueta="Tipo de movimiento"
            valor={borrador.tipo || 'todos'}
            onCambio={(v) => setBorrador({ ...borrador, tipo: v === 'todos' ? '' : v })}
            items={[{ id: 'todos', etiqueta: 'Todos' }, { id: 'gasto', etiqueta: 'Gastos' }, { id: 'ingreso', etiqueta: 'Ingresos' }, { id: 'transferencia', etiqueta: 'Transferencias' }]}
          />
        </div>
        <Casilla checked={borrador.sin_categoria} onChange={(e) => setBorrador({ ...borrador, sin_categoria: e.target.checked })}>Solo sin categoría</Casilla>
        <Casilla checked={borrador.con_sugerencia} onChange={(e) => setBorrador({ ...borrador, con_sugerencia: e.target.checked })}>Solo con sugerencia</Casilla>
        <div className="flex flex-wrap gap-2">
          <Boton type="submit" variante="tinta">Filtrar</Boton>
          <Boton onClick={() => { setBorrador(FILTROS_VACIOS); aplicar(FILTROS_VACIOS); }}>Limpiar</Boton>
        </div>
      </form>

      <div aria-live="polite" aria-busy={est.estado === 'cargando' || undefined}>
        {est.estado === 'error' ? (
          <EstadoError mensaje={mensajeError(est.error)} onReintentar={est.reintentar} />
        ) : !datos ? (
          <EstadoCarga etiqueta="Cargando movimientos…" />
        ) : items.length === 0 ? (
          <EstadoVacio
            titulo={hay ? 'Ningún movimiento coincide' : 'Todavía no hay movimientos'}
            texto={hay ? 'Pruebe con otros filtros.' : 'Agregue un movimiento a mano o importe un archivo CSV de su banco.'}
            {...(hay ? {} : { enlace: { href: '/importar', etiqueta: 'Importar CSV' } })}
          />
        ) : (
          <div className={est.estado === 'cargando' ? 'opacity-60 transition-opacity' : 'transition-opacity'}>
            <Tabla titulo="Movimientos, del más reciente al más antiguo">
              <Cabecera>
                <Th>Fecha</Th><Th>Descripción</Th><Th>Cuenta</Th><Th>Categoría</Th><Th num>Importe</Th><Th>Acciones</Th>
              </Cabecera>
              <Cuerpo>
                {items.map((t) => (
                  <Fila key={t.id} apagada={Boolean(t.anulada_en)}>
                    <Celda etiqueta="Fecha">{fechaSegura(t.fecha)}</Celda>
                    <Celda etiqueta="Descripción">
                      <span className="break-words">{t.descripcion}</span>{' '}
                      <Etiqueta>{TIPOS_MOVIMIENTO[t.tipo]}</Etiqueta>
                    </Celda>
                    <Celda etiqueta="Cuenta">{nombreCuenta(t.cuenta_id)}</Celda>
                    <Celda etiqueta="Categoría">
                      <CeldaCategoria
                        t={t}
                        categorias={categorias}
                        valor={catLocal[t.id] ?? t.categoria_id ?? ''}
                        ocupado={acciones.ocupada(`cat:${t.id}`) || acciones.ocupada(`sug:${t.id}`)}
                        onCambiar={(x, c) => void cambiarCategoria(x, c)}
                        onAceptar={(x) => void aceptarSugerencia(x)}
                      />
                    </Celda>
                    <Celda etiqueta="Importe" num>{`${importeMovimiento(t.importe)}${esNegativo(t.importe) ? ' (sale)' : ' (entra)'}`}</Celda>
                    <Celda etiqueta="Acciones">
                      <div className="flex flex-wrap gap-2">
                        <Boton pequeno data-id={t.id} data-accion="editar" aria-label={`Editar «${t.descripcion}»`} onClick={() => { setDescartando(false); setHoja({ modo: 'editar', t }); }}>Editar</Boton>
                        <Boton pequeno data-id={t.id} data-accion="anular" aria-label={`Anular «${t.descripcion}»`} onClick={() => setAnulando(t)}>Anular</Boton>
                      </div>
                    </Celda>
                  </Fila>
                ))}
              </Cuerpo>
            </Tabla>
            <nav aria-label="Paginación" className="mt-3 flex flex-wrap items-center gap-3">
              <Boton disabled={efectiva === 0} onClick={() => ir(efectiva - 1)}>Anterior</Boton>
              <span aria-live="polite">Página {efectiva + 1}</span>
              <Boton
                disabled={!datos.p.siguiente}
                onClick={() => {
                  if (!datos.p.siguiente) return;
                  cursores.current = [...cursores.current.slice(0, efectiva + 1), datos.p.siguiente];
                  ir(efectiva + 1);
                }}
              >
                Siguiente
              </Boton>
            </nav>
          </div>
        )}
      </div>

      <Hoja abierta={hoja !== null} onCerrar={cerrarHoja} titulo={hoja?.modo === 'editar' ? 'Editar movimiento' : 'Agregar movimiento'} lado="derecha">
        {hoja ? (
          <FormularioMovimiento
            movimiento={hoja.modo === 'editar' ? hoja.t : null}
            cuentas={cuentas}
            categorias={categorias}
            recordar={recordar}
            onSucio={onSucio}
            descartando={descartando}
            onSeguir={() => setDescartando(false)}
            onCancelar={cerrarHoja}
            onDescartar={forzarCierre}
            onGuardado={(id) => {
              pedirFoco(id ? `[data-id="${id}"][data-accion="editar"]` : '#nuevo-movimiento');
              forzarCierre();
              reiniciar();
            }}
          />
        ) : null}
      </Hoja>
      <Confirmacion
        abierta={anulando !== null}
        titulo="Anular movimiento"
        pregunta={anulando ? `¿Anular «${anulando.descripcion}» por ${importeMovimiento(anulando.importe)}?` : ''}
        detalle="El movimiento deja de contar en las cifras. Reimportar el archivo no lo revive."
        etiquetaOk="Anular"
        etiquetaNo="Conservar"
        ocupado={acciones.ocupada('anular')}
        onOk={() => void anular()}
        onNo={() => setAnulando(null)}
      />
    </div>
  );
}
