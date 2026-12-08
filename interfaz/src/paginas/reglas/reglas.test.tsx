import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { categoria, pagina, problema, renderizar, simularApi } from '@/lib/ayudas-prueba';
import type { Regla } from '@/lib/tipos-api';
import Reglas, { precedencia } from '.';

afterEach(() => vi.unstubAllGlobals());

const regla = (id: string, patron: string, extra: Partial<Regla> = {}): Regla => ({
  id, patron, tipo_patron: 'contiene', categoria_id: 'k1', naturaleza: 'gasto', prioridad: 100, activa: true, origen: 'usuario',
  creado_en: '2026-03-01T00:00:00Z', ...extra,
} as Regla);

const cats = pagina([categoria('k1', 'Alimentación'), categoria('k2', 'Viejo', 'gasto', false), categoria('k3', 'Salario', 'ingreso')]);
const nombres = () => within(screen.getByRole('table')).getAllByRole('rowheader').map((c) => c.textContent);

describe('Reglas', () => {
  it('precedencia: correcciones, luego exacto/prefijo/contiene, prioridad, texto más largo', () => {
    const [r1, r2, r3, r4, r5, r6, r7] = [
      regla('1', 'a', { tipo_patron: 'contiene', origen: 'correccion' }),
      regla('2', 'b', { tipo_patron: 'exacto' }),
      regla('3', 'c', { tipo_patron: 'prefijo' }),
      regla('4', 'dd', { prioridad: 5 }),
      regla('5', 'ee', { prioridad: 5 }),
      regla('6', 'fff', { prioridad: 5 }),
      regla('7', 'g'),
    ] as [Regla, Regla, Regla, Regla, Regla, Regla, Regla];
    const barajado = [r4, r7, r1, r6, r3, r2, r5];
    expect([...barajado].sort(precedencia).map((r) => r.id)).toEqual(['1', '2', '3', '6', '4', '5', '7']);
  });

  it('lista en orden de precedencia y muestra origen, estado y categoría', async () => {
    simularApi({
      'GET /reglas': pagina([regla('1', 'zzz'), regla('2', 'aaa', { tipo_patron: 'exacto', activa: false }), regla('3', 'mmm', { origen: 'correccion' })]),
      'GET /categorias': cats,
    });
    renderizar(<Reglas />);
    await screen.findByRole('table');
    expect(nombres()).toEqual(['mmm', 'aaa', 'zzz']);
    expect(screen.getByText('De una corrección')).toBeInTheDocument();
    expect(screen.getByText('Inactiva')).toBeInTheDocument();
  });

  it('vacío invita a crear; valida junto a cada campo y lleva el foco al primero', async () => {
    simularApi({ 'GET /reglas': pagina([]), 'GET /categorias': cats });
    renderizar(<Reglas />);
    expect(await screen.findByText('Todavía no hay reglas')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Crear regla' }));
    expect(screen.getByText('Escriba el texto a buscar.')).toBeInTheDocument();
    expect(screen.getByText('Elija una categoría.')).toBeInTheDocument();
    expect(screen.getByLabelText('Texto a buscar')).toHaveFocus();
  });

  it('crear: solo categorías activas, aplica a pendientes y anuncia el conteo `aplicadas`', async () => {
    let items: Regla[] = [];
    const a = simularApi({
      'GET /reglas': () => pagina(items),
      'GET /categorias': cats,
      'POST /reglas': () => { items = [regla('9', 'cafe')]; return { ...items[0], aplicadas: 2 }; },
    });
    renderizar(<Reglas />);
    await screen.findByText('Todavía no hay reglas');
    const sel = screen.getByLabelText('Categoría');
    expect(within(sel).queryByRole('option', { name: /Viejo/ })).toBeNull();
    expect(within(sel).getByRole('option', { name: 'Salario (ingreso)' })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Texto a buscar'), '  cafe ');
    await userEvent.selectOptions(sel, 'k1');
    await userEvent.click(screen.getByRole('button', { name: 'Crear regla' }));
    expect(await screen.findByText('Regla creada. Clasificó 2 movimientos.')).toBeInTheDocument();
    expect(a.de('POST', '/reglas')[0]?.cuerpo).toEqual({ patron: 'cafe', tipo_patron: 'contiene', categoria_id: 'k1', prioridad: 100, aplicar_pendientes: true });
    expect(await screen.findByRole('rowheader', { name: 'cafe' })).toBeInTheDocument();
    expect(screen.getByLabelText('Texto a buscar')).toHaveValue('');
  });

  it('sin aplicar a pendientes viaja false; regla duplicada se muestra junto al campo', async () => {
    const a = simularApi({
      'GET /reglas': pagina([]), 'GET /categorias': cats,
      'POST /reglas': () => problema(409, 'regla_duplicada'),
    });
    renderizar(<Reglas />);
    await screen.findByText('Todavía no hay reglas');
    await userEvent.type(screen.getByLabelText('Texto a buscar'), 'cafe');
    await userEvent.selectOptions(screen.getByLabelText('Categoría'), 'k1');
    await userEvent.click(screen.getByLabelText('Aplicar a los movimientos sin categoría'));
    await userEvent.click(screen.getByRole('button', { name: 'Crear regla' }));
    await waitFor(() => expect(a.de('POST', '/reglas')).toHaveLength(1));
    expect(a.de('POST', '/reglas')[0]?.cuerpo).toMatchObject({ aplicar_pendientes: false });
    expect(await screen.findByLabelText('Texto a buscar')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Texto a buscar')).toHaveAccessibleDescription(/\S/); // el aviso está asociado al campo
  });

  it('activar y desactivar con PATCH', async () => {
    const a = simularApi({ 'GET /reglas': pagina([regla('1', 'cafe')]), 'GET /categorias': cats, 'PATCH /reglas/:id': regla('1', 'cafe', { activa: false }) });
    renderizar(<Reglas />);
    await userEvent.click(await screen.findByRole('button', { name: 'Desactivar la regla «cafe»' }));
    expect(await screen.findByText('Regla desactivada.')).toBeInTheDocument();
    expect(a.de('PATCH', '/reglas/1')[0]?.cuerpo).toEqual({ activa: false });
  });

  it('eliminar pide confirmación: Conservar no hace nada, Eliminar borra', async () => {
    const a = simularApi({ 'GET /reglas': pagina([regla('1', 'cafe')]), 'GET /categorias': cats, 'DELETE /reglas/:id': null });
    renderizar(<Reglas />);
    await userEvent.click(await screen.findByRole('button', { name: 'Eliminar la regla «cafe»' }));
    expect(screen.getByText('¿Eliminar la regla «cafe»?')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Conservar' }));
    expect(a.de('DELETE', '/reglas/1')).toHaveLength(0);
    await userEvent.click(screen.getByRole('button', { name: 'Eliminar la regla «cafe»' }));
    await userEvent.click(screen.getByRole('button', { name: /^Eliminar$/ }));
    expect(await screen.findByText('Regla eliminada.')).toBeInTheDocument();
    expect(a.de('DELETE', '/reglas/1')).toHaveLength(1);
  });

  it('un patrón hostil se muestra como texto', async () => {
    simularApi({ 'GET /reglas': pagina([regla('1', '<img src=x onerror=alert(1)>')]), 'GET /categorias': cats });
    renderizar(<Reglas />);
    const t = await screen.findByRole('table');
    expect(t.querySelector('img')).toBeNull();
    expect(t).toHaveTextContent('<img src=x onerror=alert(1)>');
  });

  it('error de carga con reintento', async () => {
    let falla = true;
    simularApi({ 'GET /reglas': () => (falla ? problema(500, 'x') : pagina([regla('1', 'cafe')])), 'GET /categorias': cats });
    renderizar(<Reglas />);
    const r = await screen.findByRole('button', { name: 'Reintentar' });
    falla = false;
    await userEvent.click(r);
    expect(await screen.findByRole('table')).toBeInTheDocument();
  });
});
