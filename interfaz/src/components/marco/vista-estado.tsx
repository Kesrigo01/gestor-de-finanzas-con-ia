import { CircleAlert, Inbox } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { EstadoCarga } from '@/components/ui/estados';
import type { Vista } from '@/lib/resumen-recurso';

interface Accion {
  href: string;
  etiqueta: string;
  principal?: boolean;
}

/** Estado vacío con título de encabezado y una o varias acciones. */
export function VacioVista({ titulo, texto, acciones = [], nivel = 2 }: { titulo: string; texto?: string; acciones?: Accion[]; nivel?: 2 | 3 }) {
  const H = nivel === 2 ? 'h2' : 'h3';
  return (
    <div className="grid justify-items-start gap-2 py-3 text-sm">
      <span className="cb-well grid h-10 w-10 place-items-center rounded-full" aria-hidden="true"><Inbox size={18} /></span>
      <H className="text-base font-semibold">{titulo}</H>
      {texto ? <p className="cb-muted">{texto}</p> : null}
      {acciones.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {acciones.map((a) => <Link key={a.href} to={a.href} className={a.principal ? 'cb-btn cb-btn-ink' : 'cb-btn'}>{a.etiqueta}</Link>)}
        </div>
      ) : null}
    </div>
  );
}

/** Error con salida: el mensaje es el de la tabla de errores, nunca el cuerpo crudo. */
export function ErrorVista({ error, onReintentar }: { error: unknown; onReintentar: () => void }) {
  return (
    <div role="alert" className="grid justify-items-start gap-2 py-3 text-sm">
      <span className="cb-well grid h-10 w-10 place-items-center rounded-full" aria-hidden="true"><CircleAlert size={18} /></span>
      <h2 className="text-base font-semibold">No se pudo cargar</h2>
      <p className="cb-muted">{mensajeError(error)}</p>
      <Boton variante="tinta" onClick={onReintentar}>Reintentar</Boton>
    </div>
  );
}

/**
 * Cuatro estados de un bloque: cargando, error con Reintentar, éxito (marcado ocupado mientras
 * recarga, con el contenido previo del mismo mes) y, dentro de `children`, el vacío.
 */
export function Bloque<T>({ vista, children, alto = 160, etiqueta }: { vista: Vista<T>; children: (datos: T) => ReactNode; alto?: number; etiqueta?: string }) {
  if (vista.hayError) return <ErrorVista error={vista.error} onReintentar={vista.reintentar} />;
  if (vista.datos !== null) return <div aria-busy={vista.cargando}>{children(vista.datos)}</div>;
  return <EstadoCarga alto={alto} {...(etiqueta ? { etiqueta } : {})} />;
}
