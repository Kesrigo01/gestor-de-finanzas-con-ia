/**
 * Tipos de las respuestas del tablero, tomados del esquema generado (`esquema.gen.ts`, desde el
 * OpenAPI de FastAPI). No se escriben a mano: `pnpm run tipos` los regenera y
 * `pnpm run tipos:comprobar` falla si la API cambió. Todo importe y porcentaje es una cadena
 * decimal del servidor.
 */
import type { components } from './esquema.gen';

type Esquemas = components['schemas'];

export type Dashboard = Esquemas['DashboardOut'];
export type Evolucion = Esquemas['EvolucionOut'];
export type PuntoEvolucion = Esquemas['PuntoEvolucion'];
export type Promedios = Esquemas['Promedios'];
export type PresupuestoTotal = Esquemas['PresupuestoTotal'];
export type Calendario = Esquemas['CalendarioOut'];
export type DiaCalendario = Esquemas['DiaCalendario'];
export type Distribucion = Esquemas['Distribucion'];
export type ParteDistribucion = Esquemas['ParteDistribucion'];
export type Clasificacion = Esquemas['Clasificacion'];
export type Variacion = Esquemas['Variacion'];
export type LineaPresupuesto = Esquemas['LineaPresupuesto'];
export type CategoriaGasto = Esquemas['CategoriaGasto'];
