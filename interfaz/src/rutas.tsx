import { lazy, type ComponentType, type LazyExoticComponent } from 'react';
import { Route, Routes } from 'react-router';
import { Marco } from '@/components/marco/marco';
import { PAGINAS, type IdPagina } from '@/components/marco/navegacion';

/** Un fragmento por pantalla: cada una vive en su carpeta `paginas/<id>`. */
const VISTAS: Record<IdPagina, LazyExoticComponent<ComponentType>> = {
  resumen: lazy(() => import('./paginas/resumen')),
  movimientos: lazy(() => import('./paginas/movimientos')),
  presupuestos: lazy(() => import('./paginas/presupuestos')),
  importar: lazy(() => import('./paginas/importar')),
  cuentas: lazy(() => import('./paginas/cuentas')),
  categorias: lazy(() => import('./paginas/categorias')),
  reglas: lazy(() => import('./paginas/reglas')),
  clasificacion: lazy(() => import('./paginas/clasificacion')),
  ajustes: lazy(() => import('./paginas/ajustes')),
};
const NoEncontrada = lazy(() => import('./paginas/NoEncontrada'));

/** Prefijo de convivencia temporal (ADR 0002): /nueva/… hasta alcanzar la paridad. */
export function basenameDe(ruta: string): string {
  return ruta === '/nueva' || ruta.startsWith('/nueva/') ? '/nueva' : '';
}

export function Rutas() {
  return (
    <Routes>
      <Route element={<Marco />}>
        {Object.values(PAGINAS).map((p) => {
          const Vista = VISTAS[p.id];
          return <Route key={p.id} path={p.ruta} element={<Vista />} />;
        })}
        <Route path="*" element={<NoEncontrada />} />
      </Route>
    </Routes>
  );
}
