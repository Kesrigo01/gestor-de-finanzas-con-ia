/** Tipos de las pantallas de movimientos, importación, reglas, clasificación y ajustes, tomados del esquema generado. */
import type { components } from '@/api/esquema.gen';

type E = components['schemas'];

export type Transaccion = E['TransaccionOut'];
export type TipoMovimiento = Transaccion['tipo'];
export type Cuenta = E['CuentaOut'];
export type Categoria = E['CategoriaOut'];
export type Perfil = E['PerfilOut'];
export type ConfigCsv = E['ConfigCsv'];
export type Importacion = E['ImportacionOut'];
export type Fila = E['FilaOut'];
export type Inspeccion = E['InspeccionOut'];
export type Regla = E['ReglaOut'];
export type TipoPatron = Regla['tipo_patron'];
export type Consumo = E['ConsumoOut'];
export type Previa = E['PreviaOut'];
export type ItemPrevia = E['ItemPrevia'];
export type ResultadoEjecutar = E['EjecutarOut'];
export type CategoriaAprobada = E['CategoriaAprobada'];
export type TextoAprobado = E['TextoAprobado'];
export type CategoriasEnvio = E['CategoriasEnvioOut'];
export type ResumenMes = E['ResumenOut'];
export type ConsejosMes = E['ConsejosOut'];
export type Consejo = E['ConsejoOut'];
export type EvidenciaConsejo = E['EvidenciaConsejo'];
export type PrediccionMes = E['PrediccionOut'];
export type FilaPrediccion = E['FilaPrediccion'];
export type PreviaIA = E['PreviaIAOut'];
export type IaEstadoGen = NonNullable<ResumenMes['ia_estado']>;
export type Naturaleza = CategoriaAprobada['naturaleza'];

export interface Pagina<T> {
  items: T[];
  siguiente?: string | null | undefined;
}

/** Cabecera X-Clasificacion de la confirmación de importación (tipada a mano: no está en el OpenAPI). */
export interface Clasificacion {
  por_regla: number;
  por_cache: number;
  por_ia: number;
  sugeridas: number;
  sin_categoria: number;
  ia_estado: string | null;
  textos_omitidos: number;
}
