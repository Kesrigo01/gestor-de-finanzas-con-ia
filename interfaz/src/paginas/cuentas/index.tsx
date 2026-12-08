import type { components } from '@/api/esquema.gen';
import { ListaCrud, type ConfigCrud } from '@/components/marco/lista-crud';

type Cuenta = components['schemas']['CuentaOut'];

const TIPOS: Record<Cuenta['tipo'], string> = { ahorros: 'Ahorros', corriente: 'Corriente', tarjeta: 'Tarjeta', efectivo: 'Efectivo', otra: 'Otra' };

const CONFIG: ConfigCrud<Cuenta> = {
  ruta: '/cuentas',
  singular: 'la cuenta',
  sustantivo: 'cuenta',
  etiquetaNombre: 'Nombre de la cuenta',
  etiquetaBoton: 'Crear cuenta',
  selector: { etiqueta: 'Tipo', opciones: (Object.keys(TIPOS) as Array<Cuenta['tipo']>).map((valor) => ({ valor, etiqueta: TIPOS[valor] })) },
  campoSelector: 'tipo',
  vacio: { titulo: 'Todavía no hay cuentas', texto: 'Cree su primera cuenta arriba para poder registrar o importar movimientos.' },
  columnas: [{ titulo: 'Nombre' }, { titulo: 'Tipo' }, { titulo: 'Moneda' }, { titulo: 'Estado' }],
  celdas: (c) => [
    { etiqueta: 'Nombre', texto: c.nombre },
    { etiqueta: 'Tipo', texto: TIPOS[c.tipo] },
    { etiqueta: 'Moneda', texto: c.moneda },
    { etiqueta: 'Estado', texto: c.activa ? 'Activa' : 'Inactiva' },
  ],
};

export default function Cuentas() {
  return <ListaCrud config={CONFIG} />;
}
