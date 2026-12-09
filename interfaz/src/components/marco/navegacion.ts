import {
  ArrowLeftRight, LayoutGrid, Lightbulb, PiggyBank, Settings, SlidersHorizontal, Sparkles, Tags, Upload, Wallet,
  type LucideIcon,
} from 'lucide-react';

export interface Pagina { id: string; ruta: string; titulo: string; icono: LucideIcon }

export const PAGINAS = {
  resumen: { id: 'resumen', ruta: '/', titulo: 'Resumen', icono: LayoutGrid },
  movimientos: { id: 'movimientos', ruta: '/movimientos', titulo: 'Movimientos', icono: ArrowLeftRight },
  presupuestos: { id: 'presupuestos', ruta: '/presupuestos', titulo: 'Presupuestos', icono: PiggyBank },
  importar: { id: 'importar', ruta: '/importar', titulo: 'Importar', icono: Upload },
  cuentas: { id: 'cuentas', ruta: '/cuentas', titulo: 'Cuentas', icono: Wallet },
  categorias: { id: 'categorias', ruta: '/categorias', titulo: 'Categorías', icono: Tags },
  reglas: { id: 'reglas', ruta: '/reglas', titulo: 'Reglas', icono: SlidersHorizontal },
  clasificacion: { id: 'clasificacion', ruta: '/clasificacion', titulo: 'Clasificación', icono: Sparkles },
  consejos: { id: 'consejos', ruta: '/consejos', titulo: 'Consejos', icono: Lightbulb },
  ajustes: { id: 'ajustes', ruta: '/ajustes', titulo: 'Ajustes', icono: Settings },
} as const satisfies Record<string, Pagina>;

export type IdPagina = keyof typeof PAGINAS;

/** Barra superior: lo diario. */
export const PESTANAS: IdPagina[] = ['resumen', 'movimientos', 'presupuestos', 'importar'];
/** Menú «Más» de la barra superior. */
export const MAS: IdPagina[] = ['cuentas', 'categorias', 'reglas', 'clasificacion', 'consejos', 'ajustes'];
/** Dock lateral en escritorio (además del tema). */
export const DOCK: IdPagina[] = ['ajustes', 'reglas', 'clasificacion'];
/** Hoja «Más» del móvil: todo lo que no está en el dock inferior. */
export const MAS_MOVIL: IdPagina[] = ['presupuestos', 'importar', 'cuentas', 'categorias', 'reglas', 'clasificacion', 'consejos', 'ajustes'];

/** Página a la que pertenece una ruta (coincidencia exacta o por prefijo de segmento). */
export function paginaDe(ruta: string): Pagina | null {
  const lista = Object.values(PAGINAS) as Pagina[];
  const exacta = lista.find((p) => p.ruta === ruta);
  if (exacta) return exacta;
  return lista.find((p) => p.ruta !== '/' && ruta.startsWith(p.ruta + '/')) ?? null;
}
