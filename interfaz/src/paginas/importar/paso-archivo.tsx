import { useEffect, useRef, useState, type FormEvent } from 'react';
import { llamar } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Campo } from '@/components/ui/campo';
import { Casilla } from '@/components/ui/casilla';
import { useToast } from '@/components/ui/toast';
import type { Cuenta, Inspeccion, Perfil } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { parametrosLectura, type Lectura } from './perfil-config';

export interface Entrada1 {
  cuentaId: string;
  perfilId: string;
  archivo: File | null;
  lectura: Lectura;
}

interface Props {
  cuentas: Cuenta[];
  perfiles: Perfil[];
  valor: Entrada1;
  onCambio: (v: Entrada1) => void;
  /** Con perfil elegido: crear la previa. Sin perfil: pasar a crear uno con la inspección. */
  onContinuar: (v: Entrada1, inspeccion: Inspeccion | null) => Promise<string | null>;
}

async function inspeccionar(archivo: File, l: Lectura): Promise<Inspeccion> {
  const form = new FormData();
  form.append('archivo', archivo);
  for (const [k, v] of Object.entries(parametrosLectura(l))) form.append(k, String(v));
  return llamar<Inspeccion>('POST', '/perfiles-csv/inspeccionar', { form });
}

export function PasoArchivo({ cuentas, perfiles, valor, onCambio, onContinuar }: Props) {
  const toast = useToast();
  const acciones = useAcciones();
  const raiz = useRef<HTMLFormElement>(null);
  const sugerido = useRef(false); // lo detectado se aplica una sola vez; después manda la persona
  const [errores, setErrores] = useState<{ cuenta?: string; archivo?: string }>({});
  const [intento, setIntento] = useState(0);
  const l = valor.lectura;
  const activas = cuentas.filter((c) => c.activa);

  useEffect(() => {
    if (intento > 0) raiz.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [intento]);

  const cambiarLectura = (cambio: Partial<Lectura>) => onCambio({ ...valor, lectura: { ...l, ...cambio } });

  async function continuar(ev: FormEvent) {
    ev.preventDefault();
    const e: typeof errores = {};
    if (!valor.cuentaId) e.cuenta = 'Elija la cuenta de destino.';
    if (!valor.archivo) e.archivo = 'Elija un archivo CSV.';
    setErrores(e);
    if (e.cuenta || e.archivo || !valor.archivo) {
      setIntento((n) => n + 1);
      return;
    }
    const archivo = valor.archivo;
    await acciones.ejecutar('continuar', async () => {
      let actual = valor;
      let inspeccion: Inspeccion | null = null;
      try {
        if (!valor.perfilId) {
          inspeccion = await inspeccionar(archivo, l);
          const s = inspeccion.sugerido;
          if ((s.codificacion !== l.codificacion || s.delimitador !== l.delimitador) && !sugerido.current && s.codificacion && s.delimitador) {
            sugerido.current = true;
            const ajustada = { ...l, codificacion: s.codificacion as Lectura['codificacion'], delimitador: s.delimitador };
            actual = { ...valor, lectura: ajustada };
            onCambio(actual);
            inspeccion = await inspeccionar(archivo, ajustada);
            toast.avisar('Se ajustaron la codificación y el delimitador según el archivo.');
          }
        }
      } catch (err) {
        setErrores({ archivo: mensajeError(err) });
        setIntento((n) => n + 1);
        return;
      }
      const falla = await onContinuar(actual, inspeccion);
      if (falla) {
        setErrores({ archivo: falla });
        setIntento((n) => n + 1);
      }
    });
  }

  const ocupado = acciones.ocupada('continuar');
  return (
    <form ref={raiz} onSubmit={(ev) => void continuar(ev)} noValidate className="grid gap-4">
      <p className="cb-muted m-0 text-[15px]">El archivo se lee en memoria y no se guarda. Máximo 5 MB y 10 000 filas.</p>
      <div className="grid gap-3.5 sm:grid-cols-2">
        <Campo etiqueta="Cuenta de destino" error={errores.cuenta}>
          <select className="cb-input" value={valor.cuentaId} required onChange={(e) => onCambio({ ...valor, cuentaId: e.target.value })}>
            <option value="">Elija una cuenta</option>
            {activas.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
          </select>
        </Campo>
        <Campo etiqueta="Archivo CSV" error={errores.archivo} pista={valor.archivo ? `Archivo elegido: ${valor.archivo.name}` : undefined}>
          <input
            type="file"
            accept=".csv,text/csv"
            className="cb-input py-2.5"
            required
            onChange={(e) => {
              sugerido.current = false;
              onCambio({ ...valor, archivo: e.target.files?.[0] ?? null });
            }}
          />
        </Campo>
      </div>
      <fieldset className="m-0 grid gap-3 rounded-2xl border border-[var(--cb-line)] p-3">
        <legend className="px-1 text-sm font-semibold">Lectura del archivo</legend>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Campo etiqueta="Codificación">
            <select className="cb-input" value={l.codificacion} onChange={(e) => cambiarLectura({ codificacion: e.target.value as Lectura['codificacion'] })}>
              <option value="utf-8-sig">UTF-8</option>
              <option value="cp1252">Windows-1252</option>
              <option value="latin-1">Latin-1</option>
            </select>
          </Campo>
          <Campo etiqueta="Delimitador"><input className="cb-input" maxLength={1} value={l.delimitador} required onChange={(e) => cambiarLectura({ delimitador: e.target.value })} /></Campo>
          <Campo etiqueta="Comillas"><input className="cb-input" maxLength={1} value={l.comillas} required onChange={(e) => cambiarLectura({ comillas: e.target.value })} /></Campo>
          <Campo etiqueta="Filas a omitir al inicio"><input type="number" className="cb-input" min={0} max={1000} value={l.filas_omitir} onChange={(e) => cambiarLectura({ filas_omitir: e.target.value })} /></Campo>
        </div>
        <Casilla checked={l.tiene_encabezado} onChange={(e) => cambiarLectura({ tiene_encabezado: e.target.checked })}>La primera fila es el encabezado</Casilla>
      </fieldset>
      <Campo etiqueta="Perfil CSV" pista="Un perfil guarda cómo leer el formato de su banco. No hay perfiles predefinidos.">
        <select className="cb-input" value={valor.perfilId} onChange={(e) => onCambio({ ...valor, perfilId: e.target.value })}>
          <option value="">Crear un perfil nuevo con este archivo</option>
          {perfiles.map((p) => <option key={p.id} value={p.id}>{`${p.nombre} (versión ${p.version})`}</option>)}
        </select>
      </Campo>
      <div><Boton type="submit" variante="tinta" disabled={ocupado} aria-busy={ocupado || undefined}>Continuar</Boton></div>
    </form>
  );
}
