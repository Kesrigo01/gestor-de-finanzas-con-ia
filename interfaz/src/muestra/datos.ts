/**
 * Datos SINTÉTICOS de muestra (no son del usuario ni de la API). Solo los usan la página de
 * muestra de desarrollo y las pruebas; nada de esto entra al compilado de producción.
 */
import type { Calendario, Clasificacion, Distribucion, Evolucion, PresupuestoTotal } from '@/api/tipos';
import { comoDinero } from '@/lib/formato';

const d = comoDinero;
/** Centavos -> cadena decimal exacta (la muestra no usa coma flotante para importes). */
const c = (cent: bigint) => {
  const neg = cent < 0n;
  const a = (neg ? -cent : cent).toString().padStart(3, '0');
  return d(`${neg ? '-' : ''}${a.slice(0, -2)}.${a.slice(-2)}`);
};

const FILAS: Array<[string, number, number] | [string, null, null]> = [
  ['2026-01', null, null],
  ['2026-02', 312045000, 450000000],
  ['2026-03', 298120050, 450000000],
  ['2026-04', 351000000, 462500000],
  ['2026-05', 402310025, 462500000],
  ['2026-06', 389900000, 475000000],
  ['2026-07', 512450075, 475000000],
  ['2026-08', 340225000, 475000000],
  ['2026-09', 366780000, 480000000],
  ['2026-10', 418000000, 480000000],
  ['2026-11', 395432010, 480000000],
  ['2026-12', 329000000, 210000000],
];

export const evolucionMuestra: Evolucion = {
  desde: '2026-01',
  hasta: '2026-12',
  moneda: 'COP',
  meses: FILAS.map(([mes, g, i]) =>
    g === null || i === null
      ? { mes, ingreso: null, gasto: null, balance: null, tiene_datos: false }
      : { mes, gasto: c(BigInt(g)), ingreso: c(BigInt(i)), balance: c(BigInt(i) - BigInt(g)), tiene_datos: true },
  ),
  promedios: { gasto: d('3768858.43'), ingreso: d('4707727.27'), balance: d('938868.84'), meses_incluidos: 10 },
};

export const presupuestoMuestra: PresupuestoTotal = {
  presupuesto: d('4200000.00'),
  gastado: d('3290000.00'),
  restante: d('910000.00'),
  porcentaje_usado: '78.3',
  excedido: false,
  categorias: ['Vivienda', 'Alimentación', 'Transporte', 'Ocio'],
};

export const presupuestoExcedidoMuestra: PresupuestoTotal = {
  presupuesto: d('3000000.00'),
  gastado: d('3345000.00'),
  restante: d('-345000.00'),
  porcentaje_usado: '111.5',
  excedido: true,
  categorias: ['Vivienda', 'Alimentación'],
};

// Diciembre de 2026: el 1 cae martes. Semanas de lunes a domingo.
const GASTOS_DIA = [0, 45000, 0, 128000, 22000, 0, 310000, 18000, 0, 76000, 54000, 0, 0, 91000, 150000, 0, 33000, 410000, 27000, 0, 64000, 0, 0, 88000, 0, 120000, 0, 0, 56000, -35000, 72000];
export const calendarioMuestra: Calendario = (() => {
  const max = Math.max(...GASTOS_DIA);
  return {
    mes: '2026-12',
    moneda: 'COP' as const,
    maximo: d(`${max}.00`),
    dias: GASTOS_DIA.map((g, i) => ({
      fecha: `2026-12-${String(i + 1).padStart(2, '0')}`,
      // el día 1 es martes (lunes = 0): posición desde el lunes de la primera semana = i + 1
      semana: Math.floor((i + 1) / 7) + 1,
      dia_semana: (i + 1) % 7,
      gasto: d(`${g}.00`),
      movimientos: g === 0 ? 0 : 1 + (i % 4),
      nivel: (g <= 0 ? 0 : Math.ceil((4 * g) / max)) as 0 | 1 | 2 | 3 | 4,
    })),
  };
})();

/**
 * Reparto coherente con el gasto neto de diciembre (3.290.000): las partes positivas suman
 * 3.308.000 y la categoría con reembolso neto (-18.000) queda fuera, así 3.308.000 - 18.000 = 3.290.000.
 */
export const distribucionMuestra: Distribucion = {
  partes: [
    { tipo: 'categoria', categoria_id: 'c1', nombre: 'Vivienda', gasto: d('1263000.00'), participacion: '38.2' },
    { tipo: 'categoria', categoria_id: 'c2', nombre: 'Alimentación', gasto: d('805000.00'), participacion: '24.3' },
    { tipo: 'categoria', categoria_id: 'c3', nombre: 'Transporte', gasto: d('488000.00'), participacion: '14.8' },
    { tipo: 'categoria', categoria_id: 'c4', nombre: 'Ocio', gasto: d('321000.00'), participacion: '9.7' },
    { tipo: 'otras', categoria_id: null, nombre: 'Otras', gasto: d('431000.00'), participacion: '13.0' },
  ],
  excluidas: 1,
};

/** Categorías con reembolso neto del mismo mes (las negativas de `categorias` del dashboard). */
export const reembolsosMuestra = [{ nombre: 'Devoluciones', gasto: d('-18000.00') }];

export const clasificacionMuestra: Clasificacion = { clasificables: 412, pendientes: 37, porcentaje_clasificado: '91.0' };
