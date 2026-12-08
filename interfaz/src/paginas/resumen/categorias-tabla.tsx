import { VacioVista } from '@/components/marco/vista-estado';
import { Celda, CeldaTitulo, Fila, Tabla } from '@/components/marco/tabla';
import { formatearPorcentaje } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import type { CategoriaGasto } from '@/api/tipos';

export function CategoriasTabla({ categorias }: { categorias: readonly CategoriaGasto[] }) {
  if (categorias.length === 0) return <VacioVista nivel={3} titulo="Sin gasto registrado este mes" />;
  return (
    <Tabla titulo="Gasto por categoría" columnas={[{ titulo: 'Categoría' }, { titulo: 'Gasto neto', numerica: true }, { titulo: 'Mes anterior', numerica: true }, { titulo: 'Variación', numerica: true }]}>
      {categorias.map((x, i) => (
        <Fila key={`${x.categoria_id ?? 'sin'}-${i}`}>
          <CeldaTitulo>{x.nombre}</CeldaTitulo>
          <Celda etiqueta="Gasto neto" numerica>{copExacto(x.gasto)}</Celda>
          <Celda etiqueta="Mes anterior" numerica>{copExacto(x.anterior)}</Celda>
          <Celda etiqueta="Variación" numerica>{`${copExacto(x.diferencia)}${x.porcentaje === null ? '' : ` (${formatearPorcentaje(x.porcentaje, 1)})`}`}</Celda>
        </Fila>
      ))}
    </Tabla>
  );
}
