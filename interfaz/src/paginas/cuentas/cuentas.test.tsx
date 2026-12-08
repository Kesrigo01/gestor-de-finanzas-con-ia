import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ProveedorToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';
import { json, problema, simularApi } from '@/muestra/api-falsa';
import Categorias from '../categorias';
import Cuentas from './index';

const cuenta = (id: string, nombre: string, activa = true) => ({ id, nombre, tipo: 'ahorros', moneda: 'COP', activa, creado_en: '2026-03-01T00:00:00Z' });

function pantalla(ui: React.ReactNode) {
  return render(<ProveedorMovimiento><ProveedorToast><MemoryRouter>{ui}</MemoryRouter></ProveedorToast></ProveedorMovimiento>);
}

beforeEach(() => { window.__reducir = true; });
afterEach(() => { window.__reducir = false; vi.unstubAllGlobals(); });

describe('Cuentas', () => {
  it('lista vacía: invita a crear la primera', async () => {
    simularApi({ 'GET /cuentas': () => json({ items: [], siguiente: null }) });
    pantalla(<Cuentas />);
    expect(await screen.findByRole('heading', { name: 'Todavía no hay cuentas' })).toBeInTheDocument();
  });

  it('valida el nombre junto al campo, crea con X-App-Request y devuelve el foco al campo', async () => {
    let items = [] as ReturnType<typeof cuenta>[];
    const { llamadas } = simularApi({
      'GET /cuentas': () => json({ items, siguiente: null }),
      'POST /cuentas': (_u, init) => {
        const cuerpo = JSON.parse(String(init.body)) as { nombre: string };
        items = [cuenta('1', cuerpo.nombre)];
        return json(items[0], 201);
      },
    });
    pantalla(<Cuentas />);
    await screen.findByRole('heading', { name: 'Todavía no hay cuentas' });
    await userEvent.click(screen.getByRole('button', { name: 'Crear cuenta' }));
    expect(screen.getByText('Escriba un nombre.')).toBeInTheDocument();
    const campo = screen.getByLabelText('Nombre de la cuenta');
    expect(campo).toHaveFocus();
    expect(campo).toHaveAttribute('aria-invalid', 'true');
    await userEvent.type(campo, '  Cuenta Prueba ');
    await userEvent.click(screen.getByRole('button', { name: 'Crear cuenta' }));
    expect(await screen.findByRole('rowheader', { name: 'Cuenta Prueba' })).toBeInTheDocument();
    const post = llamadas.find((l) => l.metodo === 'POST');
    expect(post?.cabeceras['X-App-Request']).toBe('1');
    expect(post?.cuerpo).toEqual({ nombre: 'Cuenta Prueba', tipo: 'ahorros' });
    await waitFor(() => expect(screen.getByLabelText('Nombre de la cuenta')).toHaveFocus());
    expect(screen.getByLabelText('Nombre de la cuenta')).toHaveValue('');
  });

  it('nombre duplicado: aviso junto al campo, sin alerta general', async () => {
    simularApi({
      'GET /cuentas': () => json({ items: [cuenta('1', 'Principal')], siguiente: null }),
      'POST /cuentas': () => problema(409, 'nombre_duplicado'),
    });
    pantalla(<Cuentas />);
    await screen.findByRole('rowheader', { name: 'Principal' });
    await userEvent.type(screen.getByLabelText('Nombre de la cuenta'), 'Principal');
    await userEvent.click(screen.getByRole('button', { name: 'Crear cuenta' }));
    expect(await screen.findByText('Ya existe una con ese nombre.')).toBeInTheDocument();
  });

  it('desactivar devuelve el foco al mismo botón (ahora «Activar»); error de PATCH no cambia el listado', async () => {
    let activa = true;
    let fallar = false;
    simularApi({
      'GET /cuentas': () => json({ items: [cuenta('1', 'Principal', activa)], siguiente: null }),
      'PATCH /cuentas/1': () => {
        if (fallar) return problema(500, 'error_interno');
        activa = !activa;
        return json(cuenta('1', 'Principal', activa));
      },
    });
    pantalla(<Cuentas />);
    await userEvent.click(await screen.findByRole('button', { name: 'Desactivar la cuenta «Principal»' }));
    const activar = await screen.findByRole('button', { name: 'Activar la cuenta «Principal»' });
    await waitFor(() => expect(activar).toHaveFocus());
    expect(screen.getByRole('cell', { name: 'Inactiva' })).toBeInTheDocument();
    fallar = true;
    await userEvent.click(activar);
    const alerta = await screen.findByRole('alert');
    expect(alerta).toHaveTextContent('Ocurrió un error interno.');
    expect(screen.getByRole('cell', { name: 'Inactiva' })).toBeInTheDocument();
  });

  it('error de carga con Reintentar', async () => {
    let falla = true;
    simularApi({ 'GET /cuentas': () => (falla ? problema(500, 'error_interno') : json({ items: [cuenta('1', 'Principal')], siguiente: null })) });
    pantalla(<Cuentas />);
    await screen.findByRole('heading', { name: 'No se pudo cargar' });
    falla = false;
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByRole('rowheader', { name: 'Principal' })).toBeInTheDocument();
  });

  it('el nombre hostil se muestra como texto', async () => {
    simularApi({ 'GET /cuentas': () => json({ items: [cuenta('1', '<img src=x onerror=alert(1)>')], siguiente: null }) });
    const { container } = pantalla(<Cuentas />);
    expect(await screen.findByRole('rowheader', { name: '<img src=x onerror=alert(1)>' })).toBeInTheDocument();
    expect(container.querySelector('img')).toBeNull();
  });

  it('recorre todas las páginas del listado', async () => {
    const { llamadas } = simularApi({
      'GET /cuentas': (u) => (u.searchParams.get('cursor') ? json({ items: [cuenta('2', 'Segunda')], siguiente: null }) : json({ items: [cuenta('1', 'Primera')], siguiente: 'c2' })),
    });
    pantalla(<Cuentas />);
    expect(await screen.findByRole('rowheader', { name: 'Segunda' })).toBeInTheDocument();
    expect(llamadas.filter((l) => l.ruta === '/cuentas')).toHaveLength(2);
  });
});

describe('Categorías', () => {
  it('crea con la naturaleza elegida y muestra la columna Naturaleza', async () => {
    let items = [] as Array<Record<string, unknown>>;
    const { llamadas } = simularApi({
      'GET /categorias': () => json({ items, siguiente: null }),
      'POST /categorias': (_u, init) => {
        const c = JSON.parse(String(init.body)) as { nombre: string; naturaleza: string };
        items = [{ id: '1', nombre: c.nombre, naturaleza: c.naturaleza, activa: true, creado_en: '2026-03-01T00:00:00Z' }];
        return json(items[0], 201);
      },
    });
    pantalla(<Categorias />);
    await screen.findByRole('heading', { name: 'Todavía no hay categorías' });
    await userEvent.type(screen.getByLabelText('Nombre de la categoría'), 'Mascotas');
    await userEvent.selectOptions(screen.getByLabelText('Naturaleza'), 'ingreso');
    await userEvent.click(screen.getByRole('button', { name: 'Crear categoría' }));
    const fila = (await screen.findByRole('rowheader', { name: 'Mascotas' })).closest('tr') as HTMLElement;
    expect(within(fila).getByRole('cell', { name: 'Ingreso' })).toBeInTheDocument();
    expect(llamadas.find((l) => l.metodo === 'POST')?.cuerpo).toEqual({ nombre: 'Mascotas', naturaleza: 'ingreso' });
  });
});
