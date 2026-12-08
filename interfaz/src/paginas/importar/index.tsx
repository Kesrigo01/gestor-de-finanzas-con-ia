import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { enviar, llamar, obtener } from '@/api/cliente';
import { ErrorApi, mensajeError } from '@/api/errores';
import { Entrada } from '@/components/ui/entrada';
import { EstadoCarga, EstadoError, EstadoVacio } from '@/components/ui/estados';
import { todas } from '@/lib/lista';
import { useRecurso } from '@/lib/recurso';
import type { ConfigCsv, Consumo, Cuenta, Importacion, Inspeccion, Perfil } from '@/lib/tipos-api';
import { LECTURA_INICIAL } from './perfil-config';
import { PasoArchivo, type Entrada1 } from './paso-archivo';
import { PasoListo } from './paso-listo';
import { PasoPerfil, type FalloPerfil } from './paso-perfil';
import { PasoPrevia, type Confirmada } from './paso-previa';

const TITULOS = ['1. Elija la cuenta y el archivo CSV', '2. Cree el perfil', '3. Revise la previa', '4. Importación terminada'] as const;
const PASOS = ['Archivo', 'Perfil', 'Revisión', 'Listo'] as const;

export default function Importar() {
  const [ciclo, setCiclo] = useState(0);
  return (
    <Entrada className="cb-pane grid gap-4 p-5 max-sm:p-4" etiqueta="Importar movimientos">
      <Asistente key={ciclo} onReiniciar={() => setCiclo((c) => c + 1)} />
    </Entrada>
  );
}

interface Guardado {
  perfil: Perfil;
  nombre: string;
  firma: string;
}

function Asistente({ onReiniciar }: { onReiniciar: () => void }) {
  const base = useRecurso('base', () =>
    Promise.all([todas<Cuenta>('/cuentas'), todas<Perfil>('/perfiles-csv'), obtener<Consumo>('/ia/consumo').catch(() => null)]),
  );
  if (base.estado === 'error') return <EstadoError mensaje={mensajeError(base.error)} onReintentar={base.reintentar} />;
  if (base.estado === 'cargando' || !base.datos) return <EstadoCarga etiqueta="Cargando…" />;
  const [cuentas, perfiles, ia] = base.datos;
  if (!cuentas.some((c) => c.activa)) {
    return <EstadoVacio titulo="Primero cree una cuenta" texto="Los movimientos importados se guardan en una cuenta." enlace={{ href: '/cuentas', etiqueta: 'Ir a cuentas' }} />;
  }
  return <Pasos cuentas={cuentas} perfilesIniciales={perfiles} ia={ia} onReiniciar={onReiniciar} />;
}

function Pasos({ cuentas, perfilesIniciales, ia, onReiniciar }: { cuentas: Cuenta[]; perfilesIniciales: Perfil[]; ia: Consumo | null; onReiniciar: () => void }) {
  const [paso, setPaso] = useState(1);
  const [entrada, setEntrada] = useState<Entrada1>({ cuentaId: '', perfilId: '', archivo: null, lectura: LECTURA_INICIAL });
  const [perfiles, setPerfiles] = useState(perfilesIniciales);
  const [inspeccion, setInspeccion] = useState<{ datos: Inspeccion; version: number } | null>(null);
  const [importacion, setImportacion] = useState<Importacion | null>(null);
  const [resultado, setResultado] = useState<Confirmada | null>(null);
  const guardado = useRef<Guardado | null>(null);
  const titulo = useRef<HTMLHeadingElement>(null);
  const primeraVez = useRef(true);

  useEffect(() => {
    if (primeraVez.current) {
      primeraVez.current = false;
      return;
    }
    titulo.current?.focus(); // el paso nuevo se anuncia y recibe el foco
  }, [paso]);

  async function crearPrevia(cuentaId: string, perfilId: string, archivo: File) {
    const form = new FormData();
    form.append('cuenta_id', cuentaId);
    form.append('perfil_id', perfilId);
    form.append('archivo', archivo);
    const imp = await llamar<Importacion>('POST', '/importaciones', { form });
    setImportacion(imp);
    setPaso(3);
  }

  /** Paso 1 → con perfil elegido crea la previa; sin perfil, pasa al asistente de perfil. */
  async function continuar(v: Entrada1, insp: Inspeccion | null): Promise<string | null> {
    if (!v.archivo) return 'Elija un archivo CSV.';
    try {
      if (v.perfilId) {
        await crearPrevia(v.cuentaId, v.perfilId, v.archivo);
      } else if (insp) {
        setInspeccion((x) => ({ datos: insp, version: (x?.version ?? 0) + 1 }));
        setPaso(2);
      }
      return null;
    } catch (e) {
      return mensajeError(e);
    }
  }

  function recordar(perfil: Perfil, nombre: string, firma: string) {
    guardado.current = { perfil, nombre, firma };
    // la lista y el selector del paso 1 reflejan siempre la versión activa
    setPerfiles((l) => [...l.filter((p) => p.nombre !== perfil.nombre), perfil]);
    return perfil;
  }

  async function guardarPerfil(nombre: string, configuracion: ConfigCsv): Promise<FalloPerfil | null> {
    const archivo = entrada.archivo;
    if (!archivo) return { mensaje: 'Elija un archivo CSV.' };
    const firma = JSON.stringify(configuracion);
    const previo = guardado.current;
    let perfil: Perfil;
    try {
      if (previo && previo.nombre === nombre && previo.firma === firma) {
        perfil = previo.perfil; // reintento tras un fallo posterior: se reutiliza el perfil ya creado
      } else if (previo && previo.nombre === nombre) {
        // cambió la configuración después de crearlo: nueva versión del mismo perfil
        perfil = recordar(await enviar<Perfil>('PUT', `/perfiles-csv/${previo.perfil.id}`, { configuracion }), nombre, firma);
      } else {
        perfil = recordar(await enviar<Perfil>('POST', '/perfiles-csv', { nombre, configuracion }), nombre, firma);
      }
    } catch (e) {
      if (e instanceof ErrorApi && e.codigo === 'nombre_duplicado') return { campo: 'nombre', mensaje: 'Ya existe un perfil con ese nombre.' };
      const campos = e instanceof ErrorApi ? e.errores.map((x) => x.campo).join(', ') : '';
      if (campos.includes('formato_fecha')) return { campo: 'formato', mensaje: 'Debe incluir día, mes y año explícitos. Ejemplo: %d/%m/%Y' };
      return { mensaje: `${mensajeError(e)}${campos ? ` (${campos})` : ''}` };
    }
    try {
      await crearPrevia(entrada.cuentaId, perfil.id, archivo);
      return null;
    } catch (e) {
      return { mensaje: mensajeError(e) };
    }
  }

  return (
    <div className="grid gap-4">
      <ol aria-label="Pasos de la importación" className="m-0 flex list-none flex-wrap gap-2 p-0">
        {PASOS.map((n, i) => (
          <li
            key={n}
            aria-current={paso === i + 1 ? 'step' : undefined}
            className={`rounded-full px-3.5 py-1.5 text-sm font-semibold ${paso === i + 1 ? 'bg-[var(--cb-pill)] text-[var(--cb-on-pill)]' : 'cb-well cb-muted'}`}
          >
            {`${i + 1}. ${n}`}
          </li>
        ))}
      </ol>
      <h2 ref={titulo} tabIndex={-1} className="m-0 text-lg font-bold outline-none">{TITULOS[paso - 1]}</h2>

      <section hidden={paso !== 1} aria-label="Cuenta y archivo">
        <PasoArchivo cuentas={cuentas} perfiles={perfiles} valor={entrada} onCambio={setEntrada} onContinuar={continuar} />
      </section>
      {inspeccion ? (
        <section hidden={paso !== 2} aria-label="Perfil del archivo">
          <PasoPerfil key={inspeccion.version} inspeccion={inspeccion.datos} lectura={entrada.lectura} onVolver={() => setPaso(1)} onGuardar={guardarPerfil} />
        </section>
      ) : null}
      {paso === 3 && importacion ? (
        <section aria-label="Revisión de la previa">
          <PasoPrevia
            key={importacion.id}
            importacion={importacion}
            ia={ia}
            onConfirmada={(r) => { setResultado(r); setPaso(4); }}
            onDescartada={onReiniciar}
          />
        </section>
      ) : null}
      {paso === 4 && resultado ? <PasoListo r={resultado} onOtra={onReiniciar} /> : null}
      <p className="m-0 text-sm">
        <Link to="/movimientos" className="cb-muted underline">Volver a movimientos</Link>
      </p>
    </div>
  );
}
