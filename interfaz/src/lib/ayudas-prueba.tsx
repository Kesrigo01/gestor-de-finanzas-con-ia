/** Ayudas de las pruebas de pantallas: API simulada con fetch y render con los proveedores de la aplicación. */
import { render } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter } from 'react-router';
import { vi } from 'vitest';
import { ProveedorToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';

export interface Llamada {
  metodo: string;
  ruta: string;
  query: URLSearchParams;
  cuerpo: unknown;
}

export type Manejador = unknown | ((l: Llamada) => unknown);

const JSON_TIPO = { 'Content-Type': 'application/json' };

export const respuesta = (cuerpo: unknown, estado = 200, cabeceras: Record<string, string> = {}) =>
  new Response(estado === 204 ? null : JSON.stringify(cuerpo), { status: estado, headers: { ...JSON_TIPO, ...cabeceras } });

export const problema = (estado: number, codigo: string) =>
  new Response(JSON.stringify({ codigo, title: 'Error' }), { status: estado, headers: { 'Content-Type': 'application/problem+json' } });

export const pagina = <T,>(items: T[], siguiente: string | null = null) => ({ items, siguiente });

export interface ApiSimulada {
  llamadas: Llamada[];
  /** Llamadas de un método y una ruta exactos. */
  de: (metodo: string, ruta: string) => Llamada[];
}

/**
 * Sustituye fetch. Cada clave es «MÉTODO /ruta» (con `:param` para un segmento variable); el valor es el
 * cuerpo JSON de la respuesta, una Response, o una función que lo calcula (puede ser asíncrona). Una ruta sin
 * manejador falla la prueba, para que nada quede sin simular.
 */
export function simularApi(rutas: Record<string, Manejador>): ApiSimulada {
  const llamadas: Llamada[] = [];
  const patrones = Object.entries(rutas).map(([k, v]) => {
    const [metodo, ruta] = k.split(' ') as [string, string];
    return { metodo, re: new RegExp(`^${ruta.replace(/:[a-z_]+/g, '[^/]+')}$`), v };
  });
  vi.stubGlobal(
    'fetch',
    vi.fn(async (entrada: string, init?: RequestInit) => {
      const [camino = '', q = ''] = entrada.split('?');
      const ruta = camino.replace(/^\/api\/v1/, '');
      const metodo = init?.method ?? 'GET';
      const cuerpo: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : (init?.body ?? null);
      const llamada: Llamada = { metodo, ruta, query: new URLSearchParams(q), cuerpo };
      llamadas.push(llamada);
      const m = patrones.find((p) => p.metodo === metodo && p.re.test(ruta));
      if (!m) throw new Error(`Sin simular: ${metodo} ${ruta}`);
      const v = typeof m.v === 'function' ? await (m.v as (l: Llamada) => unknown)(llamada) : m.v;
      return v instanceof Response ? v : respuesta(v ?? null, metodo === 'DELETE' ? 204 : 200);
    }),
  );
  return { llamadas, de: (metodo, ruta) => llamadas.filter((l) => l.metodo === metodo && l.ruta === ruta) };
}

export function diferido<T>() {
  let ok!: (v: T) => void;
  const p = new Promise<T>((a) => {
    ok = a;
  });
  return { p, ok };
}

/** Pinta con movimiento reducido, avisos y enrutador. */
export function renderizar(ui: ReactElement, ruta = '/') {
  window.__reducir = true;
  return render(
    <ProveedorMovimiento>
      <ProveedorToast>
        <MemoryRouter initialEntries={[ruta]}>{ui}</MemoryRouter>
      </ProveedorToast>
    </ProveedorMovimiento>,
  );
}

export const cuenta = (id: string, nombre: string, activa = true) => ({ id, nombre, activa, creado_en: '2026-01-01T00:00:00Z', moneda: 'COP', tipo: 'ahorros' });
export const categoria = (id: string, nombre: string, naturaleza: 'gasto' | 'ingreso' = 'gasto', activa = true) => ({ id, nombre, naturaleza, activa, creado_en: '2026-01-01T00:00:00Z' });
export const movimiento = (id: string, descripcion: string, extra: Record<string, unknown> = {}) => ({
  id, descripcion, fecha: '2026-03-01', importe: '-1000.00', tipo: 'gasto', cuenta_id: 'c1', categoria_id: null, origen_categoria: 'ninguna',
  confianza: null, anulada_en: null, importacion_id: null, origen: 'manual', ...extra,
});
