import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ProveedorToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';
import { json, prediccionFalsa, problema, simularApi } from '@/muestra/api-falsa';
import { PanelPrediccion } from './prediccion';
import { RealPrevistoBloque } from './real-previsto';

const N = ' ';

function pintar(ui: React.ReactElement) {
  return render(<ProveedorMovimiento><ProveedorToast><MemoryRouter>{ui}</MemoryRouter></ProveedorToast></ProveedorMovimiento>);
}

beforeEach(() => { window.__reducir = true; });
afterEach(() => { window.__reducir = false; vi.unstubAllGlobals(); });

describe('PanelPrediccion', () => {
  it('pide la previsión del mes siguiente al visto y muestra total, rango, método, historia, avisos y los dos MAE tal como vienen', async () => {
    const { llamadas } = simularApi({ 'GET /predicciones/*': (u) => json(prediccionFalsa(u.pathname.split('/').pop() ?? '')) });
    pintar(<PanelPrediccion mes="2026-12" />);
    expect(await screen.findByTestId('prediccion-total')).toHaveTextContent(`$${N}1.234.567,50`);
    expect(llamadas[0]?.ruta).toBe('/predicciones/2027-01');
    expect(screen.getByTestId('prediccion-mes')).toHaveTextContent('enero de 2027');
    expect(screen.getByTestId('prediccion-rango')).toHaveTextContent(`$${N}1.000.000 a $${N}1.500.000,25`);
    expect(screen.getByTestId('prediccion-metodo')).toHaveTextContent('Suma de las categorías');
    expect(screen.getByTestId('prediccion-historia')).toHaveTextContent('6');
    expect(screen.getByTestId('mae-modelo')).toHaveTextContent(`$${N}120.000`);
    expect(screen.getByTestId('mae-base')).toHaveTextContent(`$${N}150.000,50`);
    expect(screen.getByTestId('prediccion-aviso')).toHaveTextContent('Se excluyeron meses sin movimientos');
    const tabla = screen.getByRole('table', { name: 'Previsión por categoría' });
    const fila = within(tabla).getByRole('rowheader', { name: 'Alimentación' }).closest('tr') as HTMLElement;
    expect(fila).toHaveTextContent(`$${N}800.000`);
    expect(fila).toHaveTextContent(`incluye NETFLIX.COM ($${N}20.000)`);
    expect(within(tabla).getByRole('rowheader', { name: 'Sin categoría' })).toBeInTheDocument();
  });

  it('sin previsión: botón para generar; el POST usa el mes siguiente y muestra el resultado', async () => {
    let generada = false;
    const { llamadas } = simularApi({
      'GET /predicciones/*': (u) => json({ mes: u.pathname.split('/').pop(), moneda: 'COP', estado: 'sin_generar', generable: true, generada_en: null, total: null, categorias: [] }),
      'POST /predicciones/*': (u) => { generada = true; return json(prediccionFalsa(u.pathname.split('/')[4] ?? '')); },
    });
    pintar(<PanelPrediccion mes="2026-12" />);
    await userEvent.click(await screen.findByRole('button', { name: 'Generar previsión' }));
    expect(await screen.findByTestId('prediccion-total')).toBeInTheDocument();
    expect(generada).toBe(true);
    expect(llamadas.find((l) => l.metodo === 'POST')?.ruta).toBe('/predicciones/2027-01/generar');
    expect(screen.getByRole('button', { name: 'Volver a generar previsión' })).toBeInTheDocument();
  });

  it('un mes que ya empezó no se puede generar: no hay botón', async () => {
    simularApi({ 'GET /predicciones/*': (u) => json({ mes: u.pathname.split('/').pop(), moneda: 'COP', estado: 'sin_generar', generable: false, generada_en: null, total: null, categorias: [] }) });
    pintar(<PanelPrediccion mes="2026-03" />);
    expect(await screen.findByText('No se generó una previsión para este mes.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /previsión/ })).toBeNull();
  });

  it('desactualizada y congelada se avisan', async () => {
    simularApi({ 'GET /predicciones/*': (u) => json(prediccionFalsa(u.pathname.split('/').pop() ?? '', { estado: 'desactualizado' })) });
    pintar(<PanelPrediccion mes="2026-12" />);
    expect(await screen.findByText(/Desactualizada: los movimientos cambiaron/)).toBeInTheDocument();
    vi.unstubAllGlobals();
    simularApi({ 'GET /predicciones/*': (u) => json(prediccionFalsa(u.pathname.split('/').pop() ?? '', { estado: 'congelado', generable: false })) });
    pintar(<PanelPrediccion mes="2026-12" />);
    expect(await screen.findByText(/Congelada: el mes ya empezó/)).toBeInTheDocument();
  });

  it('sin historia: solo el aviso del servidor; con poca historia: MAE «sin evaluar»', async () => {
    const vacia = prediccionFalsa('2027-01', { categorias: [] });
    vacia.total = { ...vacia.total, metodo: 'sin_datos', valor: null, minimo: null, maximo: null, meses_historia: 0, mae_modelo: null, mae_base: null,
      advertencias: [{ codigo: 'sin_historia', mensaje: 'Aún no hay un mes completo con movimientos: no se puede predecir.' }] } as never;
    simularApi({ 'GET /predicciones/*': () => json(vacia) });
    pintar(<PanelPrediccion mes="2026-12" />);
    expect(await screen.findByText(/Aún no hay un mes completo con movimientos/)).toBeInTheDocument();
    expect(screen.queryByTestId('prediccion-total')).toBeNull();
    vi.unstubAllGlobals();
    const poca = prediccionFalsa('2027-01');
    poca.total = { ...poca.total, mae_modelo: null, mae_base: null } as never;
    simularApi({ 'GET /predicciones/*': () => json(poca) });
    pintar(<PanelPrediccion mes="2026-12" />);
    expect(await screen.findAllByText(/Sin evaluar: hacen falta al menos 4 meses/)).not.toHaveLength(0);
  });

  it('error al generar: mensaje de la tabla de errores, no el cuerpo crudo', async () => {
    simularApi({
      'GET /predicciones/*': (u) => json({ mes: u.pathname.split('/').pop(), moneda: 'COP', estado: 'sin_generar', generable: true, generada_en: null, total: null, categorias: [] }),
      'POST /predicciones/*': () => problema(409, 'mes_no_permitido'),
    });
    pintar(<PanelPrediccion mes="2026-12" />);
    await userEvent.click(await screen.findByRole('button', { name: 'Generar previsión' }));
    const alerta = await screen.findByRole('alert');
    expect(alerta).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Generar previsión' })).toBeEnabled());
  });
});

describe('RealPrevistoBloque', () => {
  const punto = (mes: string, extra = {}) => ({ mes, tiene_datos: true, real: '100000.00', parcial: false, previsto: null, previsto_minimo: null, previsto_maximo: null, ...extra });

  it('con meses congelados dibuja el gráfico y muestra real, previsto y rango en la tabla', () => {
    pintar(<RealPrevistoBloque datos={{ desde: '2026-09', hasta: '2026-11', moneda: 'COP', previsto_estado: 'disponible', meses: [punto('2026-09'), punto('2026-10', { previsto: '90000.00', previsto_minimo: '80000.00', previsto_maximo: '120000.25' }), punto('2026-11', { parcial: true })] } as never} />);
    expect(screen.getByTestId('grafico-real-previsto')).toHaveAttribute('aria-hidden', 'true');
    const fila = screen.getByRole('rowheader', { name: 'octubre de 2026' }).closest('tr') as HTMLElement;
    expect(fila).toHaveTextContent(`$${N}100.000`);
    expect(fila).toHaveTextContent(`$${N}90.000`);
    expect(fila).toHaveTextContent(`$${N}80.000 a $${N}120.000,25`);
    expect(screen.getByRole('rowheader', { name: 'noviembre de 2026 (en curso)' })).toBeInTheDocument();
    // el mes en curso se dibuja punteado y sin relleno, con su propia leyenda; los demás, rayados
    const grafico = screen.getByTestId('grafico-real-previsto');
    expect(grafico.querySelectorAll('[data-parcial="true"]')).toHaveLength(1);
    expect(grafico.querySelectorAll('.cb-hatch').length).toBeGreaterThanOrEqual(2);
    expect(within(grafico).getByText('Mes en curso (gasto parcial)')).toBeInTheDocument();
  });

  it('sin mes en curso no hay leyenda de parcial', () => {
    pintar(<RealPrevistoBloque datos={{ desde: '2026-09', hasta: '2026-10', moneda: 'COP', previsto_estado: 'disponible', meses: [punto('2026-10', { previsto: '90000.00', previsto_minimo: '80000.00', previsto_maximo: '120000.00' })] } as never} />);
    expect(screen.queryByText('Mes en curso (gasto parcial)')).toBeNull();
  });

  it('sin previsión guardada no hay gráfico y se explica cuándo aparecerá', () => {
    pintar(<RealPrevistoBloque datos={{ desde: '2026-09', hasta: '2026-10', moneda: 'COP', previsto_estado: 'no_disponible', meses: [punto('2026-09')] } as never} />);
    expect(screen.queryByTestId('grafico-real-previsto')).toBeNull();
    expect(screen.getByText(/se congela cuando ese mes empieza/)).toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Gasto real; previsto aún no disponible' })).toBeInTheDocument();
  });
});
