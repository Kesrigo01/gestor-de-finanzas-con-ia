import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ProveedorToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';
import { dashboardFalso, json, problema, rutasResumen, simularApi } from '@/muestra/api-falsa';
import Resumen from './index';

// Testing Library normaliza los espacios del DOM (incluido el no separable): las consultas usan espacio normal.
const N = ' ';

function pantalla(ruta: string) {
  return render(
    <ProveedorMovimiento>
      <ProveedorToast>
        <MemoryRouter initialEntries={[ruta]}><Resumen /></MemoryRouter>
      </ProveedorToast>
    </ProveedorMovimiento>,
  );
}

beforeEach(() => { window.__reducir = true; });
afterEach(() => { window.__reducir = false; vi.unstubAllGlobals(); });

describe('Resumen', () => {
  it('muestra las cifras del servidor, sin calcular nada en el navegador, y pide con el mes de la URL', async () => {
    const { llamadas } = simularApi(rutasResumen((mes) => json(dashboardFalso(mes))));
    pantalla('/?mes=2026-03');
    expect((await screen.findAllByText(`$${N}3.000.000`)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(`$${N}75.470,50`).length).toBeGreaterThan(0);
    expect(screen.getAllByText(`$${N}2.924.529,50`).length).toBeGreaterThan(0);
    expect(screen.getByText(`$${N}1.000.000 más que en febrero de 2026`)).toBeInTheDocument();
    const d = llamadas.find((l) => l.ruta === '/dashboard');
    expect(d?.params.get('mes')).toBe('2026-03');
    expect(llamadas.find((l) => l.ruta === '/graficos/evolucion')?.params.get('desde')).toBe('2025-04');
    expect(llamadas.every((l) => l.metodo === 'GET')).toBe(true);
    expect(await screen.findByText('Mostrando marzo de 2026.')).toBeInTheDocument();
    // real frente a previsto sin meses con previsión; la previsión del mes siguiente aún sin generar
    expect(screen.getAllByText('Aún no disponible').length).toBeGreaterThanOrEqual(1);
    expect(await screen.findByText('Aún no se generó la previsión de este mes. Se calcula con sus movimientos, sin usar IA.')).toBeInTheDocument();
  });

  it('un mes que no es válido no llega a la API: se usa el mes en curso', async () => {
    const { llamadas } = simularApi(rutasResumen((mes) => json(dashboardFalso(mes))));
    pantalla('/?mes=9999-12');
    await screen.findByText(/no es válido; se muestra el mes en curso/);
    await waitFor(() => expect(llamadas.some((l) => l.ruta === '/dashboard')).toBe(true));
    expect(llamadas.every((l) => !(l.params.get('mes') ?? '').startsWith('9999'))).toBe(true);
    expect(llamadas.every((l) => !(l.params.get('hasta') ?? '').startsWith('9999'))).toBe(true);
  });

  it('descarta la respuesta antigua: marzo llega tarde y no pisa a abril', async () => {
    let soltarMarzo!: () => void;
    const marzo = new Promise<void>((r) => { soltarMarzo = r; });
    simularApi(rutasResumen(async (mes) => {
      if (mes === '2026-03') {
        await marzo;
        return json(dashboardFalso('2026-03'));
      }
      return json(dashboardFalso(mes, { tiene_datos: false, ingreso: '0.00', gasto: '0.00', balance: '0.00' }));
    }));
    pantalla('/?mes=2026-03');
    await userEvent.click(screen.getByRole('button', { name: /Mes siguiente/ }));
    expect(await screen.findByRole('heading', { name: 'Sin movimientos en abril de 2026' })).toBeInTheDocument();
    await act(async () => { soltarMarzo(); await Promise.resolve(); });
    await new Promise((r) => setTimeout(r, 30));
    expect(screen.getByRole('heading', { name: 'Sin movimientos en abril de 2026' })).toBeInTheDocument();
    expect(screen.queryAllByText(`$${N}3.000.000`)).toHaveLength(0);
  });

  it('error del dashboard con Reintentar; el mensaje sale de la tabla, no del cuerpo crudo', async () => {
    let falla = true;
    simularApi(rutasResumen((mes) => (falla ? problema(500, 'error_interno', 'detalle interno que no debe verse') : json(dashboardFalso(mes)))));
    pantalla('/?mes=2026-03');
    expect((await screen.findAllByRole('heading', { name: 'No se pudo cargar' })).length).toBeGreaterThan(0);
    expect(screen.queryByText(/detalle interno/)).toBeNull();
    falla = false;
    await userEvent.click(screen.getAllByRole('button', { name: 'Reintentar' })[0] as HTMLElement);
    expect((await screen.findAllByText(`$${N}3.000.000`)).length).toBeGreaterThan(0);
  });

  it('mes sin datos: estado vacío con acciones y sin tarjetas de cifras', async () => {
    simularApi(rutasResumen((mes) => json(dashboardFalso(mes, { tiene_datos: false }))));
    pantalla('/?mes=2026-04');
    expect(await screen.findByRole('heading', { name: 'Sin movimientos en abril de 2026' })).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'Importar movimientos' }).length).toBeGreaterThan(0);
    expect(screen.queryByText('Ingreso', { selector: 'h2' })).toBeNull();
  });
});
