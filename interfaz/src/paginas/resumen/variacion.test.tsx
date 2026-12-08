import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { Comparacion } from './tipos';
import { textoComparacion, Variacion } from './variacion';

const N = ' ';
const cmp = (extra: Partial<Comparacion> = {}): Comparacion => ({
  mes_anterior: '2026-02',
  anterior_tiene_datos: true,
  ingreso: { anterior: '2000000.00', diferencia: '1000000.00', porcentaje: '50.0' },
  gasto: { anterior: '50000.00', diferencia: '25470.50', porcentaje: '50.9' },
  balance: { anterior: '1950000.00', diferencia: '-10.00', porcentaje: null },
  ...extra,
});

describe('comparación con el mes anterior', () => {
  it('sin mes anterior: no hay con qué comparar', () => {
    const c = cmp({ anterior_tiene_datos: false });
    expect(textoComparacion(c, { anterior: null, diferencia: null, porcentaje: null })).toEqual({ sinBase: 'Sin movimientos en febrero de 2026: no hay con qué comparar.' });
  });
  it('más, menos e igual, con importe exacto y porcentaje del servidor sin signo', () => {
    expect(textoComparacion(cmp(), cmp().ingreso)).toEqual({ sentido: 'sube', texto: `$${N}1.000.000 más que en febrero de 2026`, porcentaje: `50,0${N}%` });
    expect(textoComparacion(cmp(), { anterior: '10.00', diferencia: '-8500.50', porcentaje: '-85.0' })).toEqual({ sentido: 'baja', texto: `$${N}8.500,50 menos que en febrero de 2026`, porcentaje: `85,0${N}%` });
    expect(textoComparacion(cmp(), { anterior: '10.00', diferencia: '0.00', porcentaje: '0.0' })).toMatchObject({ sentido: 'igual', texto: 'Igual que en febrero de 2026' });
  });
  it('base no positiva: porcentaje no calculable', () => {
    const r = textoComparacion(cmp(), cmp().balance);
    expect(r).toMatchObject({ sentido: 'baja', porcentaje: null });
    expect('texto' in r && r.texto).toBe(`$${N}10 menos que en febrero de 2026; porcentaje no calculable porque la base no es positiva.`);
  });
  it('el gasto no usa verde o rojo: tono neutro y palabras', () => {
    const { container } = render(<Variacion cmp={cmp()} v={cmp().gasto} tono="neutro" />);
    expect(container.querySelector('.cb-delta.is-neutral')).not.toBeNull();
    expect(screen.getByText(/más que en febrero de 2026/)).toBeInTheDocument();
  });
});
