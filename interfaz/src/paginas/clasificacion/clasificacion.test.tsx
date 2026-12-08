import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { categoria, diferido, movimiento, pagina, problema, renderizar, simularApi, type Llamada } from '@/lib/ayudas-prueba';
import { notificarPrivacidadCambiada } from '@/lib/privacidad-version';
import Clasificacion from '.';

afterEach(() => vi.unstubAllGlobals());

const consumo = {
  ia_habilitada: true, estado: 'activa', motivo: null, aviso_80: false, porcentaje_usado: 12, modelo: 'modelo-falso', mes: '2026-12',
  tope_usd: '5.0000', gastado_usd: '0.0600', reservado_usd: '0.0000', disponible_usd: '4.9400',
};
const previaIA = (extra: Record<string, unknown> = {}) => ({
  items: [{ texto: 'TIENDA UNO', naturaleza: 'gasto', movimientos: 2 }, { texto: 'TIENDA DOS', naturaleza: 'gasto', movimientos: 1 }],
  categorias: [{ nombre: 'Alimentación', naturaleza: 'gasto' }], categorias_omitidas: 0, resueltos_sin_ia: 1, sin_envio: 0, ia_estado: null, lotes: 1, ...extra,
});
const resultado = { procesados: 3, por_regla: 1, por_cache: 0, por_ia: 1, sugeridas: 0, sin_categoria: 1, textos_enviados: 1, textos_omitidos: 0, ia_estado: 'usada' };

function api(extra: Record<string, unknown> = {}) {
  return simularApi({
    'GET /ia/consumo': consumo,
    'GET /categorias': pagina([categoria('k1', 'Alimentación')]),
    'GET /transacciones': (l: Llamada) => pagina(l.query.get('con_sugerencia') ? [] : [movimiento('m1', 'TIENDA UNO'), movimiento('m2', 'TIENDA DOS')]),
    'POST /clasificacion/previa': previaIA(),
    'POST /clasificacion/ejecutar': resultado,
    ...extra,
  });
}

async function preparar() {
  renderizar(<Clasificacion />);
  await userEvent.click(await screen.findByRole('button', { name: 'Preparar clasificación' }));
  await screen.findByRole('region', { name: 'Previa de la clasificación' });
}
const casillas = () => within(screen.getByRole('table', { name: 'Textos que se enviarían a la IA' })).getAllByRole('checkbox') as HTMLInputElement[];

describe('Clasificación: previa y privacidad', () => {
  it('las casillas vienen desmarcadas, el botón dice que no hay nada que enviar y solo reglas está disponible', async () => {
    api();
    await preparar();
    expect(casillas()).toHaveLength(2);
    expect(casillas().every((c) => !c.checked)).toBe(true);
    expect(screen.getByRole('button', { name: 'Marque al menos un texto para enviar' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Clasificar solo con reglas' })).toBeEnabled();
    expect(screen.getByTestId('cla-categorias')).toHaveTextContent('Alimentación (gasto)');
  });

  it('el botón dice cuántos textos envía y viaja exactamente lo marcado y las categorías mostradas', async () => {
    const a = api();
    await preparar();
    await userEvent.click(screen.getByLabelText('Enviar «TIENDA DOS» (gasto)'));
    const boton = screen.getByRole('button', { name: 'Enviar 1 texto marcado y clasificar' });
    await userEvent.click(boton);
    const [ej] = a.de('POST', '/clasificacion/ejecutar');
    expect(ej?.cuerpo).toEqual({
      ids: ['m1', 'm2'], usar_ia: true, reclasificar: false,
      textos: [{ texto: 'TIENDA DOS', naturaleza: 'gasto' }], categorias: [{ nombre: 'Alimentación', naturaleza: 'gasto' }],
    });
    expect(await screen.findByTestId('cla-resultado')).toHaveTextContent('La IA clasificó los textos enviados.');
    expect(screen.queryByRole('region', { name: 'Previa de la clasificación' })).toBeNull(); // la previa se gastó
  });

  it('solo reglas no envía textos ni categorías', async () => {
    const a = api({ 'POST /clasificacion/ejecutar': { ...resultado, ia_estado: null, por_ia: 0 } });
    await preparar();
    await userEvent.click(screen.getByLabelText('Enviar «TIENDA UNO» (gasto)')); // marcada, pero se elige solo reglas
    await userEvent.click(screen.getByRole('button', { name: 'Clasificar solo con reglas' }));
    const [ej] = a.de('POST', '/clasificacion/ejecutar');
    expect(ej?.cuerpo).toEqual({ ids: ['m1', 'm2'], usar_ia: false, reclasificar: false });
    expect(await screen.findByTestId('cla-resultado')).toHaveTextContent('No hizo falta consultar a la IA.');
  });

  it('cambiar la reclasificación invalida la previa y lo marcado', async () => {
    api();
    await preparar();
    await userEvent.click(screen.getByRole('button', { name: 'Marcar todos' }));
    expect(casillas().every((c) => c.checked)).toBe(true);
    await userEvent.click(screen.getByLabelText(/También volver a clasificar/));
    expect(screen.queryByRole('region', { name: 'Previa de la clasificación' })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Preparar clasificación' }));
    await screen.findByRole('region', { name: 'Previa de la clasificación' });
    expect(casillas().every((c) => !c.checked)).toBe(true); // nada se hereda de la previa anterior
  });

  it('un cambio de palabras ocultas invalida la previa', async () => {
    const a = api();
    await preparar();
    await userEvent.click(screen.getByRole('button', { name: 'Marcar todos' }));
    act(() => notificarPrivacidadCambiada());
    expect(await screen.findByText(/Las palabras ocultas cambiaron: la previa ya no vale/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Enviar \d/ })).toBeNull();
    expect(a.de('POST', '/clasificacion/ejecutar')).toHaveLength(0);
  });

  it('si falla /ia/consumo al preparar, no hay previa ni envío', async () => {
    let n = 0;
    const a = api({ 'GET /ia/consumo': () => (++n === 1 ? consumo : problema(500, 'error_interno')) });
    renderizar(<Clasificacion />);
    await userEvent.click(await screen.findByRole('button', { name: 'Preparar clasificación' }));
    expect(await screen.findByText(/No se envió nada\./)).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Previa de la clasificación' })).toBeNull();
    expect(screen.queryByRole('button', { name: /clasificar$/ })).toBeNull();
    expect(a.de('POST', '/clasificacion/ejecutar')).toHaveLength(0);
  });

  it('si falla la previa, no hay previa ni envío y se puede reintentar', async () => {
    let n = 0;
    const a = api({ 'POST /clasificacion/previa': () => (++n === 1 ? problema(500, 'error_interno') : previaIA()) });
    renderizar(<Clasificacion />);
    await userEvent.click(await screen.findByRole('button', { name: 'Preparar clasificación' }));
    expect(await screen.findByText(/No se envió nada\./)).toBeInTheDocument();
    expect(a.de('POST', '/clasificacion/ejecutar')).toHaveLength(0);
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
    await screen.findByRole('region', { name: 'Previa de la clasificación' });
    expect(casillas().every((c) => !c.checked)).toBe(true);
  });

  it('con la IA agotada no hay lista de envío: solo reglas', async () => {
    api({ 'POST /clasificacion/previa': previaIA({ ia_estado: 'tope_agotado', items: [] }), 'GET /ia/consumo': { ...consumo, estado: 'tope_agotado', motivo: 'tope_agotado' } });
    await preparar();
    expect(screen.queryByRole('table', { name: 'Textos que se enviarían a la IA' })).toBeNull();
    expect(screen.queryByRole('button', { name: /Enviar|Marque/ })).toBeNull();
    expect(screen.getByRole('button', { name: 'Clasificar solo con reglas' })).toBeEnabled();
    expect(screen.getAllByText(/Se agotó el tope mensual/).length).toBeGreaterThan(0);
  });

  it('sin categorías que mostrar no se ofrece el envío', async () => {
    api({ 'POST /clasificacion/previa': previaIA({ categorias: [] }) });
    await preparar();
    expect(screen.queryByRole('table', { name: 'Textos que se enviarían a la IA' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Clasificar solo con reglas' })).toBeEnabled();
  });

  it('«solo reglas» y el envío no corren a la vez y no se duplican', async () => {
    const d = diferido<unknown>();
    const a = api({ 'POST /clasificacion/ejecutar': () => d.p });
    await preparar();
    await userEvent.click(screen.getByRole('button', { name: 'Marcar todos' }));
    const envio = screen.getByRole('button', { name: 'Enviar 2 textos marcados y clasificar' });
    await userEvent.click(envio);
    expect(screen.getByRole('button', { name: 'Clasificar solo con reglas' })).toBeDisabled();
    expect(envio).toBeDisabled();
    await userEvent.click(envio);
    await userEvent.click(screen.getByRole('button', { name: 'Clasificar solo con reglas' }));
    expect(a.de('POST', '/clasificacion/ejecutar')).toHaveLength(1);
    await act(async () => d.ok(resultado));
    expect(await screen.findByTestId('cla-resultado')).toBeInTheDocument();
  });

  it('una previa lenta de una reclasificación anterior se descarta', async () => {
    const d = diferido<unknown>();
    let n = 0;
    api({ 'POST /clasificacion/previa': () => (++n === 1 ? d.p : previaIA()) });
    renderizar(<Clasificacion />);
    await userEvent.click(await screen.findByRole('button', { name: 'Preparar clasificación' }));
    await userEvent.click(screen.getByLabelText(/También volver a clasificar/)); // invalida lo que está en vuelo
    await act(async () => d.ok(previaIA()));
    expect(screen.queryByRole('region', { name: 'Previa de la clasificación' })).toBeNull();
  });

  it('al desmontar se borra la previa y lo que llegue después se ignora', async () => {
    const d = diferido<unknown>();
    const a = api({ 'POST /clasificacion/previa': () => d.p });
    const { unmount } = renderizar(<Clasificacion />);
    await userEvent.click(await screen.findByRole('button', { name: 'Preparar clasificación' }));
    unmount();
    await act(async () => d.ok(previaIA()));
    expect(a.de('POST', '/clasificacion/ejecutar')).toHaveLength(0);
    renderizar(<Clasificacion />);
    await screen.findByRole('button', { name: 'Preparar clasificación' });
    expect(screen.queryByRole('region', { name: 'Previa de la clasificación' })).toBeNull();
  });

  it('el texto con HTML se muestra como texto', async () => {
    api({ 'POST /clasificacion/previa': previaIA({ items: [{ texto: '<img src=x onerror=alert(1)>TIENDA', naturaleza: 'gasto', movimientos: 1 }] }) });
    await preparar();
    const tabla = screen.getByRole('table', { name: 'Textos que se enviarían a la IA' });
    expect(tabla).toHaveTextContent('<img src=x onerror=alert(1)>TIENDA');
    expect(tabla.querySelector('img')).toBeNull();
  });

  it('la IA sin texto pendiente dice que no queda nada que enviar', async () => {
    api({ 'POST /clasificacion/previa': previaIA({ items: [] }) });
    await preparar();
    expect(screen.getByText('No queda nada por enviar a la IA.')).toBeInTheDocument();
  });

  it('el estado de la IA y su aviso del 80 %', async () => {
    api({ 'GET /ia/consumo': { ...consumo, porcentaje_usado: 80, aviso_80: true } });
    renderizar(<Clasificacion />);
    expect(await screen.findByText('Ya usó el 80 % del tope mensual de la IA.')).toBeInTheDocument();
    expect(screen.getByTestId('ia-estado')).toHaveTextContent('Activa');
    expect(screen.getByTestId('ia-estado')).toHaveTextContent('US$');
  });

  it('un error de /ia/consumo se muestra con Reintentar', async () => {
    let n = 0;
    api({ 'GET /ia/consumo': () => (++n === 1 ? problema(500, 'error_interno') : consumo) });
    renderizar(<Clasificacion />);
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'Reintentar' }).length).toBeGreaterThan(0));
    await userEvent.click(screen.getAllByRole('button', { name: 'Reintentar' })[0] as HTMLElement);
    expect(await screen.findByTestId('ia-estado')).toBeInTheDocument();
  });

  it('las sugerencias se aceptan con recordar y se recargan', async () => {
    let aceptada = false;
    const a = api({
      'GET /transacciones': (l: Llamada) => pagina(l.query.get('con_sugerencia') && !aceptada ? [movimiento('m1', 'TIENDA UNO', { categoria_sugerida_id: 'k1', confianza_sugerida: '0.400' })] : []),
      'POST /transacciones/:id/sugerencia/aceptar': () => {
        aceptada = true;
        return movimiento('m1', 'TIENDA UNO');
      },
    });
    renderizar(<Clasificacion />);
    expect(await screen.findByText('Confianza 40 %')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Aceptar la sugerencia Alimentación para «TIENDA UNO»' }));
    expect(a.de('POST', '/transacciones/m1/sugerencia/aceptar')[0]?.cuerpo).toEqual({ recordar: true });
    expect(await screen.findByText('No hay sugerencias')).toBeInTheDocument();
  });
});
