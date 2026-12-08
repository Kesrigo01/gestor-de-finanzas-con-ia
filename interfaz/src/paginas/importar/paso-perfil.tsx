import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Boton } from '@/components/ui/boton';
import { Campo } from '@/components/ui/campo';
import { Casilla } from '@/components/ui/casilla';
import type { ConfigCsv, Inspeccion } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { construirConfig, PERFIL_INICIAL, validarPerfil, type CampoPerfil, type FormPerfil, type Lectura } from './perfil-config';

export interface FalloPerfil {
  campo?: 'nombre' | 'formato';
  mensaje: string;
}

interface Props {
  inspeccion: Inspeccion;
  lectura: Lectura;
  onVolver: () => void;
  /** Guarda (o reutiliza, o versiona) el perfil y crea la previa. Devuelve el fallo, si lo hubo. */
  onGuardar: (nombre: string, config: ConfigCsv) => Promise<FalloPerfil | null>;
}

function Columna({ etiqueta, valor, onCambio, columnas, error, vacio }: {
  etiqueta: string; valor: string; onCambio: (v: string) => void; columnas: Array<{ valor: string; texto: string }>; error?: string | undefined; vacio?: string;
}) {
  return (
    <Campo etiqueta={etiqueta} error={error}>
      <select className="cb-input" value={valor} onChange={(e) => onCambio(e.target.value)}>
        <option value="">{vacio ?? 'Elija una columna'}</option>
        {columnas.map((c) => <option key={c.valor} value={c.valor}>{c.texto}</option>)}
      </select>
    </Campo>
  );
}

export function PasoPerfil({ inspeccion, lectura, onVolver, onGuardar }: Props) {
  const acciones = useAcciones();
  const raiz = useRef<HTMLFormElement>(null);
  const [f, setF] = useState<FormPerfil>(PERFIL_INICIAL);
  const [errores, setErrores] = useState<Partial<Record<CampoPerfil, string>>>({});
  const [general, setGeneral] = useState('');
  const [intento, setIntento] = useState(0);
  const set = (c: Partial<FormPerfil>) => setF((x) => ({ ...x, ...c }));

  useEffect(() => {
    if (intento > 0) raiz.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [intento]);

  const conEnc = lectura.tiene_encabezado;
  const columnas = inspeccion.columnas.map((nombre, i) => ({ valor: conEnc ? nombre : String(i), texto: conEnc ? nombre : `Columna ${i + 1}` }));

  async function guardar(ev: FormEvent) {
    ev.preventDefault();
    setGeneral('');
    const e = validarPerfil(f);
    setErrores(e);
    if (Object.keys(e).length) {
      setIntento((n) => n + 1);
      return;
    }
    await acciones.ejecutar('guardar', async () => {
      const fallo = await onGuardar(f.nombre.trim(), construirConfig(lectura, f));
      if (!fallo) return;
      if (fallo.campo) {
        setErrores({ [fallo.campo]: fallo.mensaje });
        setIntento((n) => n + 1);
      } else {
        setGeneral(fallo.mensaje);
      }
    });
  }

  const ocupado = acciones.ocupada('guardar');
  return (
    <div className="grid gap-4">
      <p className="cb-muted m-0 text-[15px]">Así se ven las primeras filas del archivo. Indique qué columna es cada dato.</p>
      <div className="cb-scroll min-w-0 overflow-x-auto">
        <table className="w-full border-collapse text-left text-[15px]">
          <caption className="sr-only">Primeras filas del archivo</caption>
          <thead>
            <tr>{columnas.map((c) => <th key={c.valor} scope="col" className="cb-muted whitespace-nowrap px-3 py-2 text-sm font-semibold">{c.texto}</th>)}</tr>
          </thead>
          <tbody>
            {inspeccion.filas.map((fila, i) => (
              <tr key={i} className="border-t border-[var(--cb-line)]">
                {columnas.map((c, j) => <td key={c.valor} className="px-3 py-2">{fila[j] ?? ''}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <form ref={raiz} onSubmit={(ev) => void guardar(ev)} noValidate className="grid gap-4">
        <Campo etiqueta="Nombre del perfil" error={errores.nombre}>
          <input className="cb-input" maxLength={80} required value={f.nombre} onChange={(e) => set({ nombre: e.target.value })} />
        </Campo>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Columna etiqueta="Columna de la fecha" valor={f.fecha} onCambio={(v) => set({ fecha: v })} columnas={columnas} error={errores.fecha} />
          <Columna etiqueta="Columna de la descripción" valor={f.desc} onCambio={(v) => set({ desc: v })} columnas={columnas} error={errores.desc} />
          <Columna etiqueta="Columna de la referencia (opcional)" valor={f.ref} onCambio={(v) => set({ ref: v })} columnas={columnas} vacio="Sin referencia" />
          <Campo etiqueta="Formato de la fecha" pista="Ejemplo: %d/%m/%Y para 31/12/2026. No se adivina entre día y mes." error={errores.formato}>
            <input className="cb-input" required value={f.formato} onChange={(e) => set({ formato: e.target.value })} />
          </Campo>
          <Campo etiqueta="Separador decimal"><input className="cb-input" maxLength={1} required value={f.dec} onChange={(e) => set({ dec: e.target.value })} /></Campo>
          <Campo etiqueta="Separador de miles (opcional)"><input className="cb-input" maxLength={1} value={f.mil} onChange={(e) => set({ mil: e.target.value })} /></Campo>
          <Campo etiqueta="Cómo viene el importe">
            <select className="cb-input" value={f.modo} onChange={(e) => set({ modo: e.target.value as FormPerfil['modo'] })}>
              <option value="con_signo">Una columna con signo (negativo = sale)</option>
              <option value="debito_credito">Dos columnas: débito y crédito</option>
              <option value="importe_indicador">Una columna más un indicador (D/C)</option>
            </select>
          </Campo>
        </div>
        {f.modo === 'con_signo' ? (
          <div className="grid gap-3.5 sm:grid-cols-2">
            <Columna etiqueta="Columna del importe" valor={f.valor} onCambio={(v) => set({ valor: v })} columnas={columnas} error={errores.valor} />
            <Casilla checked={f.invertir} onChange={(e) => set({ invertir: e.target.checked })}>Invertir el signo</Casilla>
          </div>
        ) : null}
        {f.modo === 'debito_credito' ? (
          <div className="grid gap-3.5 sm:grid-cols-2">
            <Columna etiqueta="Columna del débito" valor={f.deb} onCambio={(v) => set({ deb: v })} columnas={columnas} error={errores.deb} />
            <Columna etiqueta="Columna del crédito" valor={f.cre} onCambio={(v) => set({ cre: v })} columnas={columnas} error={errores.cre} />
          </div>
        ) : null}
        {f.modo === 'importe_indicador' ? (
          <div className="grid gap-3.5 sm:grid-cols-2">
            <Columna etiqueta="Columna del importe" valor={f.imp2} onCambio={(v) => set({ imp2: v })} columnas={columnas} error={errores.imp2} />
            <Columna etiqueta="Columna del indicador" valor={f.ind} onCambio={(v) => set({ ind: v })} columnas={columnas} error={errores.ind} />
            <Campo etiqueta="Valor que indica débito"><input className="cb-input" maxLength={20} value={f.vd} onChange={(e) => set({ vd: e.target.value })} /></Campo>
            <Campo etiqueta="Valor que indica crédito"><input className="cb-input" maxLength={20} value={f.vc} onChange={(e) => set({ vc: e.target.value })} /></Campo>
          </div>
        ) : null}
        <Campo etiqueta="Textos que marcan una transferencia (uno por línea, opcional)">
          <textarea className="cb-input py-2.5" rows={2} maxLength={2000} value={f.trans} onChange={(e) => set({ trans: e.target.value })} />
        </Campo>
        <Casilla checked={f.unica} onChange={(e) => set({ unica: e.target.checked })}>La referencia es única por movimiento</Casilla>
        {general ? <p role="alert" className="m-0 text-sm font-semibold text-[var(--cb-down)]">{general}</p> : null}
        <div className="flex flex-wrap gap-2">
          <Boton type="submit" variante="tinta" disabled={ocupado} aria-busy={ocupado || undefined}>Guardar perfil y ver la previa</Boton>
          <Boton onClick={onVolver}>Volver</Boton>
        </div>
      </form>
    </div>
  );
}
