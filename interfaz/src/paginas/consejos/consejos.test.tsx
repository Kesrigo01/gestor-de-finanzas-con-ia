import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { problema, renderizar, simularApi, type Llamada } from '@/lib/ayudas-prueba';
import { desescapar } from '@/lib/texto';
import Consejos from '.';

afterEach(() => vi.unstubAllGlobals());

const N = ' ';
const variacion = { anterior: '500000.50', diferencia: '104999.75', porcentaje: '21.0' };
const resumen = (extra: Record<string, unknown> = {}) => ({
  mes: '2026-10', estado: 'vigente', desactualizado: false, ia_estado: null, generado_en: '2026-11-02T10:00:00Z', origen: 'plantilla',
  texto: 'En octubre de 2026 gastó $ 605.000,25 en Ropa &amp; calzado.',
  datos: {
    mes: '2026-10', parcial: false, tiene_datos: true, mes_anterior: '2026-09', anterior_tiene_datos: true,
    ingreso: '3000000.00', gasto: '605000.25', balance: '2394999.75',
    comparacion: { ingreso: variacion, gasto: variacion, balance: variacion }, categorias: [],
  },
  ...extra,
});
const evidencia = {
  periodo: '2026-10', periodo_base: ['2026-07', '2026-08', '2026-09'], categoria_id: 'c1', categoria_nombre: 'Alimentación',
  valores: [{ clave: 'gasto', etiqueta: 'Gasto del mes', valor: '300000.00', tipo: 'dinero' }, { clave: 'razon_pct', etiqueta: 'Gasto sobre el promedio', valor: '120.0', tipo: 'porcentaje' }],
  detalle: [], formula: 'gasto del mes >= 120 % del promedio', umbral: '120 % del promedio y $ 50.000', parametros: {},
  transacciones: ['11111111-1111-4111-8111-111111111111'], transacciones_total: 1,
};
const consejo = (extra: Record<string, unknown> = {}) => ({
  id: 'k1', mes: '2026-10', regla: 'exceso_categoria', clave: 'c1', evidencia, texto: 'Su gasto en Alimentación fue $ 300.000.', origen: 'plantilla',
  estado: 'activo', actualizado_en: '2026-11-02T10:00:00Z', ...extra,
});
const consejos = (items: unknown[] = [consejo()], extra: Record<string, unknown> = {}) => ({ mes: '2026-10', completo: true, estado: 'vigente', detectados: items.length, items, ...extra });
const previa = (extra: Record<string, unknown> = {}) => ({
  ia_estado: null, ia_motivo: null, aviso_80: false, porcentaje_usado: 0,
  solicitudes: [{ proposito: 'resumen', sistema: 'Instrucciones fijas', entrada: { hechos: { gasto: 'sube' } }, huella: 'h'.repeat(64) }], ...extra,
});

describe('desescapar', () => {
  it('revierte solo las cinco entidades que escapa el servidor', () => {
    expect(desescapar('Ropa &amp; &lt;b&gt; &quot;x&quot; &#x27;y&#x27; &nbsp;')).toBe('Ropa & <b> "x" \'y\' &nbsp;');
  });
});

describe('Consejos: resumen', () => {
  it('muestra las cifras del servidor y el texto desescapado como texto, sin calcular', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos([]) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    const cifras = await screen.findByTestId('resumen-cifras');
    expect(cifras).toHaveTextContent(`$${N}3.000.000`);
    expect(cifras).toHaveTextContent(`$${N}605.000,25`);
    expect(cifras).toHaveTextContent(`$${N}2.394.999,75`);
    expect(screen.getByTestId('resumen-texto')).toHaveTextContent('Ropa & calzado');
    expect(screen.getByText(/Plantilla local/)).toBeInTheDocument();
  });

  it('avisa si está desactualizado', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen({ desactualizado: true, estado: 'desactualizado' }), 'GET /consejos': consejos([]) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    expect(await screen.findByText(/cambiaron después de generar este resumen/)).toBeInTheDocument();
  });

  it('generar sin IA no envía huellas', async () => {
    const a = simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos([]), 'POST /resumenes/2026-10/generar': resumen({ ia_estado: null }) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    await userEvent.click(await screen.findByRole('button', { name: 'Generar resumen sin IA' }));
    await screen.findByText(/generado con la plantilla local/);
    expect(a.llamadas.find((l) => l.metodo === 'POST')?.cuerpo).toEqual({ usar_ia: false, aprobadas: [] });
  });

  it('la previa muestra la entrada exacta; nada se envía sin marcar la casilla y viaja solo la huella aprobada', async () => {
    const a = simularApi({
      'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos([]), 'POST /resumenes/2026-10/previa': previa(),
      'POST /resumenes/2026-10/generar': resumen({ ia_estado: 'usada', origen: 'ia' }),
    });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    await userEvent.click(await screen.findByRole('button', { name: 'Revisar envío a la IA (resumen)' }));
    const region = await screen.findByRole('region', { name: 'Previa del envío a la IA: resumen' });
    expect(within(region).getByTestId('previa-entrada').textContent).toBe(JSON.stringify({ hechos: { gasto: 'sube' } }, null, 2));
    const casilla = within(region).getByRole('checkbox', { name: /Apruebo enviar exactamente esto/ });
    const enviar = within(region).getByRole('button', { name: 'Enviar y generar resumen con IA' });
    expect(casilla).not.toBeChecked();
    expect(enviar).toBeDisabled();
    await userEvent.click(casilla);
    await userEvent.click(enviar);
    await screen.findByText(/La IA redactó el texto/);
    expect(a.llamadas.filter((l) => l.metodo === 'POST').at(-1)?.cuerpo).toEqual({ usar_ia: true, aprobadas: ['h'.repeat(64)] });
  });

  it('con la IA apagada la previa lo dice y no ofrece enviar', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos([]), 'POST /resumenes/2026-10/previa': previa({ ia_estado: 'deshabilitada', ia_motivo: 'ia_apagada', solicitudes: [] }) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    await userEvent.click(await screen.findByRole('button', { name: 'Revisar envío a la IA (resumen)' }));
    expect(await screen.findByText(/Para usarla, ponga IA_HABILITADA/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Enviar y generar/ })).toBeNull();
  });

  it('avisa al 80 % del tope', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos([]), 'POST /resumenes/2026-10/previa': previa({ aviso_80: true, porcentaje_usado: 82 }) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    await userEvent.click(await screen.findByRole('button', { name: 'Revisar envío a la IA (resumen)' }));
    expect(await screen.findByText('Ya usó el 82 % del tope mensual de la IA.')).toBeInTheDocument();
  });

  it('mes sin movimientos: no hay nada que resumir ni generar', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen({ texto: null, estado: 'sin_generar', datos: { ...resumen().datos, tiene_datos: false } }), 'GET /consejos': consejos([]) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    expect(await screen.findByText(/no hay nada que resumir/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Generar resumen sin IA' })).toBeNull();
  });
});

describe('Consejos: lista y evidencia', () => {
  it('muestra la evidencia siempre, con los IDs de los movimientos', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos() });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    const ev = await screen.findByTestId('evidencia');
    expect(ev).toHaveTextContent(`$${N}300.000`);
    expect(ev).toHaveTextContent('120,0');
    expect(ev).toHaveTextContent('gasto del mes >= 120 % del promedio');
    expect(ev).toHaveTextContent('120 % del promedio y $ 50.000');
    expect(ev).toHaveTextContent('11111111-1111-4111-8111-111111111111');
    expect(ev).toHaveTextContent('julio de 2026, agosto de 2026, septiembre de 2026');
  });

  it('descartar y restaurar llaman a PATCH y actualizan la tarjeta', async () => {
    const a = simularApi({
      'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos(),
      'PATCH /consejos/k1': (l: Llamada) => consejo({ estado: (l.cuerpo as { estado: string }).estado }),
    });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    await userEvent.click(await screen.findByRole('button', { name: /Descartar el consejo/ }));
    await userEvent.click(await screen.findByRole('button', { name: /Restaurar el consejo/ }));
    await screen.findByRole('button', { name: /Descartar el consejo/ });
    expect(a.llamadas.filter((l) => l.metodo === 'PATCH').map((l) => l.cuerpo)).toEqual([{ estado: 'descartado' }, { estado: 'activo' }]);
  });

  it('mes en curso: solo dice que los consejos son para meses completos', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos([], { completo: false, estado: 'no_disponible' }) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    expect(await screen.findByText(/solo para meses completos/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Generar consejos sin IA' })).toBeNull();
  });

  it('desactualizado se avisa y los obsoletos no se listan', async () => {
    simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': consejos([consejo(), consejo({ id: 'k2', estado: 'obsoleto' })], { estado: 'desactualizado' }) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    expect(await screen.findByText(/ya no coinciden con lo que detectan las reglas/)).toBeInTheDocument();
    expect(screen.getAllByTestId('evidencia')).toHaveLength(1);
    expect(screen.getByText(/1 consejo\(s\) anteriores ya no aplican/)).toBeInTheDocument();
  });

  it('un error al cargar se puede reintentar', async () => {
    let n = 0;
    simularApi({ 'GET /resumenes/2026-10': resumen(), 'GET /consejos': () => (n++ === 0 ? problema(500, 'error_interno') : consejos([])) });
    renderizar(<Consejos />, '/consejos?mes=2026-10');
    await userEvent.click(await screen.findByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText(/no detectaron nada que aconsejar/)).toBeInTheDocument();
  });
});
