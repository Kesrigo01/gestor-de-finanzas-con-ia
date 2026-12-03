import { $ } from './ui.js';
import { iniciarCrud } from './crud.js';

iniciarCrud({
  ruta: '/categorias', singular: 'la categoría',
  vacio: { titulo: 'Todavía no hay categorías', texto: 'Cree una categoría arriba.' },
  celdas: (c) => [c.nombre, c.naturaleza === 'gasto' ? 'Gasto' : 'Ingreso', c.activa ? 'Activa' : 'Inactiva'],
  cuerpoAlta: (nombre) => ({ nombre, naturaleza: $('c-tipo').value }),
});
