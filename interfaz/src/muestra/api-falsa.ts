/**
 * API simulada para las pruebas de pantalla (vitest). Datos SINTÉTICOS, no del usuario.
 * Cada ruta recibe la URL y el `RequestInit` y devuelve una `Response` (o una promesa de ella).
 */
import { vi } from 'vitest';
import type { Dashboard } from '@/api/tipos';
import { calendarioMuestra, clasificacionMuestra, distribucionMuestra, evolucionMuestra, presupuestoMuestra } from './datos';

export type Manejador = (url: URL, init: RequestInit) => Response | Promise<Response>;

export function json(cuerpo: unknown, estado = 200): Response {
  return new Response(JSON.stringify(cuerpo), { status: estado, headers: { 'Content-Type': 'application/json' } });
}
export function problema(estado: number, codigo: string, title = 'Error'): Response {
  return new Response(JSON.stringify({ codigo, title }), { status: estado, headers: { 'Content-Type': 'application/problem+json' } });
}

export interface Llamada { metodo: string; ruta: string; params: URLSearchParams; cabeceras: Record<string, string>; cuerpo: unknown }

/** Reemplaza `fetch`: una tabla «MÉTODO /ruta» → manejador. Registra cada llamada. */
export function simularApi(rutas: Record<string, Manejador>) {
  const llamadas: Llamada[] = [];
  const f = vi.fn(async (entrada: string, init: RequestInit = {}) => {
    const url = new URL(entrada, window.location.href);
    const metodo = (init.method ?? 'GET').toUpperCase();
    const ruta = url.pathname.replace('/api/v1', '');
    llamadas.push({ metodo, ruta, params: url.searchParams, cabeceras: (init.headers ?? {}) as Record<string, string>, cuerpo: typeof init.body === 'string' ? (JSON.parse(init.body) as unknown) : null });
    const m = rutas[`${metodo} ${ruta}`] ?? Object.entries(rutas).find(([k]) => k.endsWith('*') && `${metodo} ${ruta}`.startsWith(k.slice(0, -1)))?.[1];
    if (!m) return problema(404, 'no_encontrado');
    return m(url, init);
  });
  vi.stubGlobal('fetch', f);
  return { llamadas, f };
}

export function dashboardFalso(mes: string, extra: Partial<Dashboard> = {}): Dashboard {
  return {
    mes,
    moneda: 'COP',
    parcial: false,
    tiene_datos: true,
    ingreso: '3000000.00',
    gasto: '75470.50',
    balance: '2924529.50',
    comparacion: {
      mes_anterior: '2026-02',
      anterior_tiene_datos: true,
      ingreso: { anterior: '2000000.00', diferencia: '1000000.00', porcentaje: '50.0' },
      gasto: { anterior: '50000.00', diferencia: '25470.50', porcentaje: '50.9' },
      balance: { anterior: '1950000.00', diferencia: '974529.50', porcentaje: '50.0' },
    },
    categorias: [{ categoria_id: 'c1', nombre: 'Alimentación', gasto: '53500.50', anterior: '50000.00', diferencia: '3500.50', porcentaje: '7.0' }],
    presupuestos: [{ categoria_id: 'c1', nombre: 'Alimentación', presupuesto: '100000.00', gastado: '53500.50', restante: '46499.50', porcentaje_usado: '53.5', excedido: false }],
    presupuesto_total: presupuestoMuestra,
    distribucion: distribucionMuestra,
    clasificacion: clasificacionMuestra,
    resumen: { estado: 'no_disponible' },
    consejos: { estado: 'no_disponible' },
    prevision: { estado: 'no_disponible' },
    ...extra,
  } as Dashboard;
}

/** Resumen sin generar, con las cifras de muestra. */
export const resumenFalso = (mes: string) => ({
  mes, estado: 'sin_generar', desactualizado: false, texto: null, origen: null, ia_estado: null, generado_en: null,
  datos: { ...dashboardFalso(mes), mes_anterior: '2026-02', anterior_tiene_datos: true, comparacion: dashboardFalso(mes).comparacion, categorias: [] },
});

export const rutasResumen = (dash: (mes: string) => Response | Promise<Response>): Record<string, Manejador> => ({
  'GET /dashboard': (u) => dash(u.searchParams.get('mes') ?? ''),
  'GET /graficos/evolucion': (u) => json({ ...evolucionMuestra, hasta: u.searchParams.get('hasta') }),
  'GET /graficos/calendario': (u) => json({ ...calendarioMuestra, mes: u.searchParams.get('mes') }),
  'GET /resumenes/*': (u) => json(resumenFalso(u.pathname.split('/').pop() ?? '')),
  'GET /consejos': (u) => json({ mes: u.searchParams.get('mes'), completo: true, estado: 'sin_generar', detectados: 0, items: [] }),
  'GET /graficos/real-vs-previsto': (u) => json({ desde: u.searchParams.get('desde'), hasta: u.searchParams.get('hasta'), moneda: 'COP', previsto_estado: 'no_disponible', meses: [{ mes: '2026-03', tiene_datos: true, real: '75470.50', previsto: null }] }),
});
