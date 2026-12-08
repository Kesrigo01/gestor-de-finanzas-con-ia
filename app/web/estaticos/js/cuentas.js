import { $ } from './ui.js';
import { iniciarCrud } from './crud.js';

const TIPOS = { ahorros: 'Ahorros', corriente: 'Corriente', tarjeta: 'Tarjeta', efectivo: 'Efectivo', otra: 'Otra' };
iniciarCrud({
  ruta: '/cuentas', singular: 'la cuenta',
  vacio: { titulo: 'Todavía no hay cuentas', texto: 'Cree su primera cuenta arriba para poder registrar o importar movimientos.' },
  celdas: (c) => [c.nombre, TIPOS[c.tipo], c.moneda, c.activa ? 'Activa' : 'Inactiva'],
  cuerpoAlta: (nombre) => ({ nombre, tipo: $('c-tipo').value }),
});
