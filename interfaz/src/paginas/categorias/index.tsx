import type { components } from '@/api/esquema.gen';
import { ListaCrud, type ConfigCrud } from '@/components/marco/lista-crud';

type Categoria = components['schemas']['CategoriaOut'];

const CONFIG: ConfigCrud<Categoria> = {
  ruta: '/categorias',
  singular: 'la categoría',
  sustantivo: 'categoría',
  etiquetaNombre: 'Nombre de la categoría',
  etiquetaBoton: 'Crear categoría',
  selector: { etiqueta: 'Naturaleza', opciones: [{ valor: 'gasto', etiqueta: 'Gasto' }, { valor: 'ingreso', etiqueta: 'Ingreso' }] },
  campoSelector: 'naturaleza',
  vacio: { titulo: 'Todavía no hay categorías', texto: 'Cree una categoría arriba.' },
  columnas: [{ titulo: 'Nombre' }, { titulo: 'Naturaleza' }, { titulo: 'Estado' }],
  celdas: (c) => [
    { etiqueta: 'Nombre', texto: c.nombre },
    { etiqueta: 'Naturaleza', texto: c.naturaleza === 'gasto' ? 'Gasto' : 'Ingreso' },
    { etiqueta: 'Estado', texto: c.activa ? 'Activa' : 'Inactiva' },
  ],
};

export default function Categorias() {
  return <ListaCrud config={CONFIG} />;
}
