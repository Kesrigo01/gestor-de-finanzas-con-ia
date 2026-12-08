import { desdeProblema, ErrorApi } from './errores';

/** Único punto con fetch. Rutas relativas al mismo origen. */
export const BASE = '/api/v1';

export type Metodo = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
export type Parametros = Record<string, string | number | boolean | null | undefined>;

export interface Opciones {
  json?: unknown;
  form?: FormData;
  params?: Parametros;
}

export interface Respuesta<T> {
  cuerpo: T;
  cabeceras: Headers;
}

export function consulta(params: Parametros | undefined): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== undefined && v !== null && v !== '' && v !== false) q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : '';
}

function esJson(tipo: string | null, ...aceptados: string[]): boolean {
  const t = (tipo ?? '').split(';')[0]?.trim().toLowerCase() ?? '';
  return aceptados.includes(t);
}

export async function llamarConCabeceras<T = unknown>(
  metodo: Metodo,
  ruta: string,
  { json, form, params }: Opciones = {},
): Promise<Respuesta<T>> {
  if (!ruta.startsWith('/')) throw new TypeError('La ruta de la API debe empezar por "/"');
  const cabeceras: Record<string, string> = { Accept: 'application/json' };
  const init: RequestInit = { method: metodo, headers: cabeceras, credentials: 'same-origin' };
  // Origin lo pone el navegador (cabecera prohibida): no se simula.
  if (metodo !== 'GET') cabeceras['X-App-Request'] = '1';
  if (json !== undefined) {
    cabeceras['Content-Type'] = 'application/json';
    init.body = JSON.stringify(json);
  } else if (form) {
    init.body = form; // multipart: el navegador fija el límite
  }

  let r: Response;
  try {
    r = await fetch(BASE + ruta + consulta(params), init);
  } catch {
    throw new ErrorApi(0, 'red', 'Sin conexión');
  }

  const tipo = r.headers.get('Content-Type');
  if (!r.ok) {
    let cuerpo: unknown = null;
    if (esJson(tipo, 'application/problem+json', 'application/json')) {
      try {
        cuerpo = await r.json();
      } catch {
        cuerpo = null;
      }
    }
    throw desdeProblema(r.status, cuerpo);
  }
  if (r.status === 204) return { cuerpo: null as T, cabeceras: r.headers };
  if (!esJson(tipo, 'application/json')) throw new ErrorApi(r.status, 'respuesta_inesperada', 'Respuesta inesperada');
  try {
    return { cuerpo: (await r.json()) as T, cabeceras: r.headers };
  } catch {
    throw new ErrorApi(r.status, 'respuesta_inesperada', 'Respuesta inesperada');
  }
}

export async function llamar<T = unknown>(metodo: Metodo, ruta: string, opciones?: Opciones): Promise<T> {
  return (await llamarConCabeceras<T>(metodo, ruta, opciones)).cuerpo;
}

export const obtener = <T = unknown>(ruta: string, params?: Parametros) =>
  llamar<T>('GET', ruta, params ? { params } : {});

export const enviar = <T = unknown>(metodo: Exclude<Metodo, 'GET'>, ruta: string, json?: unknown) =>
  llamar<T>(metodo, ruta, json === undefined ? {} : { json });
