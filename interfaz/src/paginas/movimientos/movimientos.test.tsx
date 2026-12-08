import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { categoria, cuenta, diferido, movimiento, pagina, renderizar, simularApi, type Llamada } from '@/lib/ayudas-prueba';
import Movimientos from '.';

afterEach(() => vi.unstubAllGlobals());

const base = {
  'GET /cuentas': pagina([cuenta('c1', 'Cuenta Prueba')]),
  'GET /categorias': pagina([categoria('k1', 'Alimentación'), categoria('k2', 'Salario', 'ingreso')]),
};

const filas = (n: number, desde = 0) => Array.from({ length: n }, (_, i) => movimiento(`m${desde + i}`, `MOV ${desde + i}`));

describe('Movimientos: filtros y páginas', () => {
  it('cada filtro viaja como parámetro, solo si tiene valor, y limpiar los quita', async () => {
    const a = simularApi({ ...base, 'GET /transacciones': pagina(filas(1)) });
    renderizar(<Movimientos />);
    await screen.findByRole('table');
    expect(a.de('GET', '/transacciones')[0]?.query.toString()).toBe('limite=25');
    await userEvent.type(screen.getByLabelText('Desde'), '2026-03-01');
    await userEvent.type(screen.getByLabelText('Hasta'), '2026-03-31');
    await userEvent.selectOptions(screen.getByLabelText('Cuenta'), 'c1');
    await userEvent.selectOptions(screen.getByLabelText('Categoría'), 'k1');
    await userEvent.type(screen.getByLabelText('Texto en la descripción'), ' cafe ');
    await userEvent.click(screen.getByRole('radio', { name: 'Gastos' }));
    await userEvent.click(screen.getByLabelText('Solo sin categoría'));
    await userEvent.click(screen.getByLabelText('Solo con sugerencia'));
    await userEvent.click(screen.getByRole('button', { name: 'Filtrar' }));
    await waitFor(() => expect(a.de('GET', '/transacciones')).toHaveLength(2));
    const q = a.de('GET', '/transacciones')[1]?.query ?? new URLSearchParams();
    expect(Object.fromEntries(q)).toEqual({
      desde: '2026-03-01', hasta: '2026-03-31', cuenta_id: 'c1', categoria_id: 'k1', tipo: 'gasto', texto: 'cafe',
      sin_categoria: 'true', con_sugerencia: 'true', limite: '25',
    });
    await userEvent.click(screen.getByRole('button', { name: 'Limpiar' }));
    await waitFor(() => expect(a.de('GET', '/transacciones')).toHaveLength(3));
    expect(a.de('GET', '/transacciones')[2]?.query.toString()).toBe('limite=25');
  });

  it('sin resultados con filtros dice que ninguno coincide', async () => {
    simularApi({ ...base, 'GET /transacciones': (l: Llamada) => pagina(l.query.get('texto') ? [] : filas(1)) });
    renderizar(<Movimientos />);
    await screen.findByRole('table');
    await userEvent.type(screen.getByLabelText('Texto en la descripción'), 'zzz');
    await userEvent.click(screen.getByRole('button', { name: 'Filtrar' }));
    expect(await screen.findByText('Ningún movimiento coincide')).toBeInTheDocument();
  });

  it('cursores de 25: siguiente usa el cursor opaco, anterior vuelve al anterior', async () => {
    const a = simularApi({
      ...base,
      'GET /transacciones': (l: Llamada) => (l.query.get('cursor') === 'c-2' ? pagina(filas(3, 25)) : pagina(filas(25), 'c-2')),
    });
    renderizar(<Movimientos />);
    await screen.findByRole('table');
    expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(26);
    await userEvent.click(screen.getByRole('button', { name: 'Siguiente' }));
    await screen.findByText('Página 2');
    expect(a.de('GET', '/transacciones').at(-1)?.query.get('cursor')).toBe('c-2');
    expect(screen.getByRole('button', { name: 'Siguiente' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Anterior' }));
    await screen.findByText('Página 1');
    expect(screen.getByRole('button', { name: 'Anterior' })).toBeDisabled();
  });

  it('si la página queda vacía al anular su único movimiento, retrocede', async () => {
    let anulado = false;
    simularApi({
      ...base,
      'GET /transacciones': (l: Llamada) => {
        if (l.query.get('cursor') === 'c-2') return pagina(anulado ? [] : filas(1, 25));
        return pagina(filas(25), 'c-2');
      },
      'DELETE /transacciones/:id': () => { anulado = true; return null; },
    });
    renderizar(<Movimientos />);
    await screen.findByRole('table');
    await userEvent.click(screen.getByRole('button', { name: 'Siguiente' }));
    await screen.findByText('Página 2');
    await userEvent.click(screen.getByRole('button', { name: 'Anular «MOV 25»' }));
    await userEvent.click(screen.getByRole('button', { name: /^Anular$/ }));
    await screen.findByText('Página 1');
    expect(screen.getByRole('button', { name: 'Anular «MOV 0»' })).toBeInTheDocument();
  });

  it('el error de carga se reintenta', async () => {
    let falla = true;
    simularApi({
      ...base,
      'GET /transacciones': () => (falla ? new Response(JSON.stringify({ codigo: 'x' }), { status: 500, headers: { 'Content-Type': 'application/problem+json' } }) : pagina(filas(1))),
    });
    renderizar(<Movimientos />);
    const reintentar = await screen.findByRole('button', { name: 'Reintentar' });
    falla = false;
    await userEvent.click(reintentar);
    expect(await screen.findByRole('table')).toBeInTheDocument();
  });
});

describe('Movimientos: categoría, origen y sugerencia', () => {
  it('categoría en línea con recordar y sin recordar; transferencias sin categoría', async () => {
    const a = simularApi({
      ...base,
      'GET /transacciones': pagina([movimiento('m1', 'CAFE'), movimiento('m2', 'PAGO TARJETA', { tipo: 'transferencia' })]),
      'PATCH /transacciones/:id': movimiento('m1', 'CAFE', { categoria_id: 'k1', origen_categoria: 'manual' }),
    });
    renderizar(<Movimientos />);
    await screen.findByRole('table');
    const t = screen.getByLabelText('Categoría de «PAGO TARJETA»');
    expect(t).toBeDisabled();
    expect(within(t).getByRole('option', { name: 'No aplica' })).toBeInTheDocument();
    const sel = screen.getByLabelText('Categoría de «CAFE»');
    expect(within(sel).queryByRole('option', { name: 'Salario' })).toBeNull(); // solo categorías de su naturaleza
    await userEvent.selectOptions(sel, 'k1');
    expect(await screen.findByText('Categoría actualizada. Se recordará para movimientos parecidos.')).toBeInTheDocument();
    expect(a.de('PATCH', '/transacciones/m1')[0]?.cuerpo).toEqual({ categoria_id: 'k1', recordar: true });
    await userEvent.click(screen.getByLabelText('Recordar mis correcciones de categoría'));
    await userEvent.selectOptions(sel, 'k1');
    await waitFor(() => expect(a.de('PATCH', '/transacciones/m1')).toHaveLength(2));
    expect(a.de('PATCH', '/transacciones/m1')[1]?.cuerpo).toEqual({ categoria_id: 'k1', recordar: false });
  });

  it('origen, confianza (cadena del servidor con Intl) y aceptar la sugerencia', async () => {
    const a = simularApi({
      ...base,
      'GET /transacciones': pagina([
        movimiento('m1', 'CON IA', { categoria_id: 'k1', origen_categoria: 'ia', confianza: '0.87' }),
        movimiento('m2', 'SUGERIDA', { categoria_sugerida_id: 'k1', confianza_sugerida: '0.65' }),
      ]),
      'POST /transacciones/:id/sugerencia/aceptar': movimiento('m2', 'SUGERIDA', { categoria_id: 'k1' }),
    });
    renderizar(<Movimientos />);
    await screen.findByRole('table');
    expect(screen.getByText(/IA · confianza 87\s?%/)).toBeInTheDocument();
    expect(screen.getByText(/Sugerida: Alimentación · confianza 65\s?%/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: /Aceptar la sugerencia Alimentación para «SUGERIDA»/ }));
    expect(await screen.findByText('Sugerencia aceptada.')).toBeInTheDocument();
    expect(a.de('POST', '/transacciones/m2/sugerencia/aceptar')[0]?.cuerpo).toEqual({ recordar: true });
  });

  it('el texto hostil se muestra como texto y los importes son los del servidor', async () => {
    simularApi({ ...base, 'GET /transacciones': pagina([movimiento('m1', '<img src=x onerror=alert(1)>', { importe: '-8500.50' })]) });
    renderizar(<Movimientos />);
    const tabla = await screen.findByRole('table');
    expect(tabla.querySelector('img')).toBeNull();
    expect(tabla).toHaveTextContent('<img src=x onerror=alert(1)>');
    expect(tabla).toHaveTextContent('8.500,50');
  });

  it('un cambio de categoría que falla restaura la anterior y avisa', async () => {
    const d = diferido<Response>();
    simularApi({
      ...base,
      'GET /transacciones': pagina([movimiento('m1', 'CAFE')]),
      'PATCH /transacciones/:id': () => d.p,
    });
    renderizar(<Movimientos />);
    await screen.findByRole('table');
    const sel = screen.getByLabelText('Categoría de «CAFE»') as HTMLSelectElement;
    await userEvent.selectOptions(sel, 'k1');
    expect(sel).toBeDisabled();
    d.ok(new Response(JSON.stringify({ codigo: 'categoria_inactiva' }), { status: 409, headers: { 'Content-Type': 'application/problem+json' } }));
    await waitFor(() => expect(screen.getByLabelText('Categoría de «CAFE»')).toBeEnabled());
    expect((screen.getByLabelText('Categoría de «CAFE»') as HTMLSelectElement).value).toBe('');
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });
});
