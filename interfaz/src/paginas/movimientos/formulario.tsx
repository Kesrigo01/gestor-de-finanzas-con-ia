import { useEffect, useRef, useState, type FormEvent } from 'react';
import { enviar } from '@/api/cliente';
import { mensajeError, ErrorApi } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Campo } from '@/components/ui/campo';
import { useToast } from '@/components/ui/toast';
import { IMPORTE_RE } from '@/lib/texto';
import type { Categoria, Cuenta, Transaccion, TipoMovimiento } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { useFocoAlMontar } from '@/lib/useFoco';

type Campos = 'cuenta' | 'fecha' | 'importe' | 'desc' | 'cat';
type Errores = Partial<Record<Campos, string>>;

interface Props {
  /** `null` = alta; con movimiento = edición (la cuenta no se cambia). */
  movimiento: Transaccion | null;
  cuentas: Cuenta[];
  categorias: Categoria[];
  recordar: boolean;
  /** Avisa si hay cambios sin guardar (la hoja pide confirmación al cerrar). */
  onSucio: (sucio: boolean) => void;
  descartando: boolean;
  onSeguir: () => void;
  onCancelar: () => void;
  onDescartar: () => void;
  onGuardado: (id: string | null) => void;
}

const CAMPO_DE_CODIGO: Record<string, Campos> = {
  categoria_no_aplica: 'cat', categoria_inactiva: 'cat', importe_cero: 'importe', cuenta_inactiva: 'cuenta',
};

/** Contenido de la hoja lateral: alta y edición de un movimiento. Se monta nuevo en cada apertura. */
export function FormularioMovimiento({ movimiento, cuentas, categorias, recordar, onSucio, descartando, onSeguir, onCancelar, onDescartar, onGuardado }: Props) {
  const toast = useToast();
  const acciones = useAcciones();
  const raiz = useRef<HTMLFormElement>(null);
  const editando = movimiento !== null;
  const inicial = {
    cuenta: movimiento?.cuenta_id ?? '', fecha: movimiento?.fecha ?? '', importe: movimiento?.importe ?? '',
    desc: movimiento?.descripcion ?? '', tipo: (movimiento?.tipo ?? '') as '' | TipoMovimiento, cat: movimiento?.categoria_id ?? '',
  };
  const [v, setV] = useState(inicial);
  const [errores, setErrores] = useState<Errores>({});
  const [general, setGeneral] = useState('');
  const [intento, setIntento] = useState(0);
  useFocoAlMontar(raiz, editando ? '[data-primero="fecha"]' : '[data-primero="cuenta"]');

  const sucio = (Object.keys(inicial) as Array<keyof typeof inicial>).some((k) => inicial[k] !== v[k]);
  useEffect(() => {
    onSucio(sucio);
    return () => onSucio(false);
  }, [sucio, onSucio]);
  useEffect(() => {
    if (intento > 0) raiz.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [intento]);

  const importe = v.importe.trim();
  const tipoEfectivo: '' | TipoMovimiento = v.tipo || (IMPORTE_RE.test(importe) ? (importe.startsWith('-') ? 'gasto' : 'ingreso') : '');
  const opciones = tipoEfectivo === 'transferencia' ? [] : categorias.filter((c) => (c.activa || c.id === inicial.cat) && (!tipoEfectivo || c.naturaleza === tipoEfectivo));
  const cat = opciones.some((c) => c.id === v.cat) ? v.cat : '';
  const cuentasVisibles = editando ? cuentas : cuentas.filter((c) => c.activa);

  function validar(): Errores {
    const e: Errores = {};
    if (!editando && !v.cuenta) e.cuenta = 'Elija una cuenta.';
    if (!v.fecha) e.fecha = 'Indique la fecha.';
    else if (v.fecha < '2000-01-01' || v.fecha > '2100-12-31') e.fecha = 'La fecha debe estar entre 2000 y 2100.';
    if (!importe) e.importe = 'Indique el importe.';
    else if (!IMPORTE_RE.test(importe)) e.importe = 'Use solo números, punto decimal y signo menos. Ejemplo: -45000.50';
    else if (/^-?0+(\.0+)?$/.test(importe)) e.importe = 'El importe no puede ser cero.';
    if (!v.desc.trim()) e.desc = 'Escriba una descripción.';
    return e;
  }

  async function guardar(ev: FormEvent) {
    ev.preventDefault();
    const e = validar();
    setErrores(e);
    setGeneral('');
    if (Object.keys(e).length) {
      setIntento((n) => n + 1);
      return;
    }
    await acciones.ejecutar('guardar', async () => {
      try {
        if (movimiento) {
          const cambios: Record<string, unknown> = { fecha: v.fecha, importe, descripcion: v.desc.trim() };
          if (v.tipo && v.tipo !== movimiento.tipo) cambios.tipo = v.tipo;
          const nueva = cat || null;
          if (nueva !== (movimiento.categoria_id ?? null) || cambios.tipo) {
            cambios.categoria_id = nueva;
            cambios.recordar = recordar;
          }
          await enviar('PATCH', `/transacciones/${movimiento.id}`, cambios);
        } else {
          await enviar('POST', '/transacciones', {
            cuenta_id: v.cuenta, fecha: v.fecha, importe, descripcion: v.desc.trim(), tipo: v.tipo || null, categoria_id: cat || null,
          });
        }
        toast.avisar(editando ? 'Movimiento actualizado.' : 'Movimiento agregado.');
        onGuardado(movimiento?.id ?? null);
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

  const ocupado = acciones.ocupada('guardar');
  return (
    <form
      ref={raiz}
      onSubmit={(ev) => void guardar(ev)}
      onKeyDown={(ev) => {
        // Escape lo resolvemos aquí (antes de que el navegador cierre el diálogo): con borrador pregunta, y ya preguntando vuelve a editar
        if (ev.key !== 'Escape') return;
        ev.preventDefault();
        ev.stopPropagation();
        if (descartando) onSeguir();
        else onCancelar();
      }}
      noValidate className="grid gap-3.5 px-2.5 pb-2.5 pt-1" aria-label={editando ? 'Editar movimiento' : 'Agregar movimiento'}>
      <Campo etiqueta="Cuenta" error={errores.cuenta}>
        <select className="cb-input" data-primero="cuenta" value={v.cuenta} disabled={editando} required onChange={(e) => setV({ ...v, cuenta: e.target.value })}>
          {editando ? null : <option value="">Elija una cuenta</option>}
          {cuentasVisibles.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
        </select>
      </Campo>
      <Campo etiqueta="Fecha" error={errores.fecha}>
        <input type="date" className="cb-input" data-primero="fecha" min="2000-01-01" max="2100-12-31" value={v.fecha} required onChange={(e) => setV({ ...v, fecha: e.target.value })} />
      </Campo>
      <Campo etiqueta="Importe (COP)" pista="Use punto para los decimales. Ejemplo: -45000.50 para un gasto." error={errores.importe}>
        <input type="text" className="cb-input" inputMode="decimal" autoComplete="off" value={v.importe} required onChange={(e) => setV({ ...v, importe: e.target.value })} />
      </Campo>
      <Campo etiqueta="Descripción" error={errores.desc}>
        <input type="text" className="cb-input" maxLength={300} value={v.desc} required onChange={(e) => setV({ ...v, desc: e.target.value })} />
      </Campo>
      <Campo etiqueta="Tipo">
        <select className="cb-input" value={v.tipo} onChange={(e) => setV({ ...v, tipo: e.target.value as '' | TipoMovimiento })}>
          <option value="">Según el signo del importe</option>
          <option value="gasto">Gasto</option>
          <option value="ingreso">Ingreso</option>
          <option value="transferencia">Transferencia</option>
        </select>
      </Campo>
      <Campo etiqueta="Categoría" error={errores.cat} pista={tipoEfectivo === 'transferencia' ? 'Las transferencias no llevan categoría.' : undefined}>
        <select className="cb-input" value={cat} disabled={tipoEfectivo === 'transferencia'} onChange={(e) => setV({ ...v, cat: e.target.value })}>
          <option value="">Sin categoría</option>
          {opciones.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
        </select>
      </Campo>
      {general ? <p role="alert" className="m-0 text-sm font-semibold text-[var(--cb-down)]">{general}</p> : null}
      {descartando ? (
        <div role="alertdialog" aria-label="Cambios sin guardar" className="cb-well grid gap-2 rounded-2xl p-3">
          <p className="m-0 text-[15px] font-semibold">Hay cambios sin guardar. ¿Descartarlos?</p>
          <div className="flex flex-wrap gap-2">
            <Boton onClick={onDescartar}>Descartar cambios</Boton>
            <Boton variante="tinta" onClick={onSeguir}>Seguir editando</Boton>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Boton type="submit" variante="tinta" disabled={ocupado} aria-busy={ocupado || undefined}>Guardar</Boton>
          <Boton onClick={onCancelar}>Cancelar</Boton>
        </div>
      )}
    </form>
  );
}
