import { CircleAlert, Hourglass, Inbox } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { Boton } from './boton';

/** Los cuatro estados obligatorios de cada vista, además del éxito. */
export function EstadoCarga({ etiqueta = 'Cargando…', alto = 160 }: { etiqueta?: string; alto?: number }) {
  return (
    <div role="status" aria-live="polite" className="grid gap-3 py-2" style={{ minHeight: alto }}>
      <span className="sr-only">{etiqueta}</span>
      <div className="cb-skeleton h-5 w-2/5 rounded-full" aria-hidden="true" />
      <div className="cb-skeleton h-full min-h-[96px] w-full rounded-2xl" aria-hidden="true" />
    </div>
  );
}

function Bloque({ icono, titulo, children }: { icono: ReactNode; titulo: string; children?: ReactNode }) {
  return (
    <div className="grid justify-items-start gap-2 rounded-2xl py-3 text-sm">
      <span className="cb-well grid h-10 w-10 place-items-center rounded-full" aria-hidden="true">{icono}</span>
      <p className="text-base font-semibold">{titulo}</p>
      {children}
    </div>
  );
}

export function EstadoVacio({ titulo, texto, enlace }: { titulo: string; texto?: string; enlace?: { href: string; etiqueta: string } }) {
  return (
    <Bloque icono={<Inbox size={18} />} titulo={titulo}>
      {texto ? <p className="cb-muted">{texto}</p> : null}
      {enlace ? <Link to={enlace.href} className="cb-btn cb-btn-ink">{enlace.etiqueta}</Link> : null}
    </Bloque>
  );
}

export function EstadoError({ mensaje, onReintentar }: { mensaje: string; onReintentar: () => void }) {
  return (
    <div role="alert">
      <Bloque icono={<CircleAlert size={18} />} titulo="No se pudo cargar">
        <p className="cb-muted">{mensaje}</p>
        <Boton onClick={onReintentar}>Reintentar</Boton>
      </Bloque>
    </div>
  );
}

export function EstadoNoDisponible({ titulo = 'Aún no disponible', texto }: { titulo?: string; texto?: string }) {
  return (
    <Bloque icono={<Hourglass size={18} />} titulo={titulo}>
      {texto ? <p className="cb-muted">{texto}</p> : null}
    </Bloque>
  );
}
