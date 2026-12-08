import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ProveedorToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';
import { json, problema, simularApi } from '@/muestra/api-falsa';
import Presupuestos from './index';

const cat = (id: string, nombre: string, naturaleza = 'gasto', activa = true) => ({ id, nombre, naturaleza, activa, creado_en: '2026-03-01T00:00:00Z' });

function pantalla(ruta = '/?mes=2026-03') {
  return render(<ProveedorMovimiento><ProveedorToast><MemoryRouter initialEntries={[ruta]}><Presupuestos /></MemoryRouter></ProveedorToast></ProveedorMovimiento>);
}

const CATS = [cat('a', 'Alimentación'), cat('r', 'Ropa', 'gasto', false), cat('e', 'Educación', 'gasto', false), cat('s', 'Salario', 'ingreso')];

beforeEach(() => { window.__reducir = true; });
afterEach(() => { window.__reducir = false; vi.unstubAllGlobals(); });

describe('Presupuestos', () => {
  it('lista gasto activas y desactivadas con presupuesto; ingresos e inactivas sin presupuesto, no', async () => {
    simularApi({
      'GET /categorias': () => json({ items: CATS, siguiente: null }),
      'GET /presupuestos': () => json({ items: [{ categoria_id: 'r', mes: '2026-03', importe: '55000.00' }], siguiente: null }),
    });
    pantalla();
    expect(await screen.findByRole('rowheader', { name: 'Alimentación' })).toBeInTheDocument();
    expect(screen.getByRole('rowheader', { name: 'Ropa (desactivada)' })).toBeInTheDocument();
    expect(screen.queryByRole('rowheader', { name: 'Educación' })).toBeNull();
    expect(screen.queryByRole('rowheader', { name: 'Salario' })).toBeNull();
    expect(screen.getByLabelText('Presupuesto de Ropa para marzo de 2026')).toHaveValue('55000.00');
    expect(await screen.findByText('Presupuestos de marzo de 2026 cargados.')).toBeInTheDocument();
  });

  it('valida el importe, guarda con PUT y X-App-Request y deja el foco en el botón', async () => {
    const { llamadas } = simularApi({
      'GET /categorias': () => json({ items: [CATS[0]], siguiente: null }),
      'GET /presupuestos': () => json({ items: [], siguiente: null }),
      'PUT /presupuestos/a/2026-03': (_u, init) => json({ categoria_id: 'a', mes: '2026-03', importe: `${(JSON.parse(String(init.body)) as { importe: string }).importe}.00` }),
    });
    pantalla();
    const campo = await screen.findByLabelText('Presupuesto de Alimentación para marzo de 2026');
    const guardar = screen.getByRole('button', { name: 'Guardar presupuesto de Alimentación' });
    await userEvent.type(campo, '60.000');
    await userEvent.click(guardar);
    expect(screen.getByText('Escriba un importe positivo con punto decimal (0 si no quiere tope).')).toBeInTheDocument();
    expect(campo).toHaveFocus();
    expect(campo).toHaveAttribute('aria-invalid', 'true');
    await userEvent.clear(campo);
    await userEvent.type(campo, '60000');
    await userEvent.click(guardar);
    expect(await screen.findByText('Presupuesto de Alimentación guardado.')).toBeInTheDocument();
    await waitFor(() => expect(campo).toHaveValue('60000.00'));
    expect(guardar).toHaveFocus();
    const put = llamadas.find((l) => l.metodo === 'PUT');
    expect(put?.cuerpo).toEqual({ importe: '60000' });
    expect(put?.cabeceras['X-App-Request']).toBe('1');
    expect(screen.queryByText(/Escriba un importe positivo/)).toBeNull();
  });

  it('acepta 0 (sin tope), rechaza negativos, tres decimales y notación científica', async () => {
    simularApi({
      'GET /categorias': () => json({ items: [CATS[0]], siguiente: null }),
      'GET /presupuestos': () => json({ items: [], siguiente: null }),
      'PUT /presupuestos/a/2026-03': () => json({ categoria_id: 'a', mes: '2026-03', importe: '0.00' }),
    });
    pantalla();
    const campo = await screen.findByLabelText('Presupuesto de Alimentación para marzo de 2026');
    for (const mal of ['-5', '1.234', '1e3', '1,5', '']) {
      await userEvent.clear(campo);
      if (mal) await userEvent.type(campo, mal);
      await userEvent.click(screen.getByRole('button', { name: 'Guardar presupuesto de Alimentación' }));
      expect(screen.getByText(/Escriba un importe positivo/)).toBeInTheDocument();
    }
    await userEvent.clear(campo);
    await userEvent.type(campo, '0{Enter}');
    expect(await screen.findByText('Presupuesto de Alimentación guardado.')).toBeInTheDocument();
  });

  it('error del servidor al guardar: aviso junto al campo con el texto de la tabla', async () => {
    simularApi({
      'GET /categorias': () => json({ items: [CATS[0]], siguiente: null }),
      'GET /presupuestos': () => json({ items: [], siguiente: null }),
      'PUT /presupuestos/a/2026-03': () => problema(422, 'validacion'),
    });
    pantalla();
    await userEvent.type(await screen.findByLabelText('Presupuesto de Alimentación para marzo de 2026'), '1000');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar presupuesto de Alimentación' }));
    expect(await screen.findByText('Hay datos que no son válidos. Revise el formulario.')).toBeInTheDocument();
  });

  it('sin categorías de gasto activas: vacío con enlace a categorías', async () => {
    simularApi({
      'GET /categorias': () => json({ items: [CATS[3]], siguiente: null }),
      'GET /presupuestos': () => json({ items: [], siguiente: null }),
    });
    pantalla();
    expect(await screen.findByRole('heading', { name: 'No hay categorías de gasto activas' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ir a categorías' })).toHaveAttribute('href', '/categorias');
  });

  it('mes no válido: no se llama a la API con él; error de carga con Reintentar', async () => {
    let falla = true;
    const { llamadas } = simularApi({
      'GET /categorias': () => (falla ? problema(500, 'error_interno') : json({ items: [CATS[0]], siguiente: null })),
      'GET /presupuestos': () => json({ items: [], siguiente: null }),
    });
    pantalla('/?mes=2026-99');
    await screen.findByRole('heading', { name: 'No se pudo cargar' });
    expect(llamadas.every((l) => !(l.params.get('mes') ?? '').includes('99'))).toBe(true);
    falla = false;
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByRole('rowheader', { name: 'Alimentación' })).toBeInTheDocument();
  });
});
