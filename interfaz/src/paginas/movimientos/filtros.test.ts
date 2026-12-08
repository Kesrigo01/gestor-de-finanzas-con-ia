import { describe, expect, it } from 'vitest';
import { aParametros, FILTROS_VACIOS, hayFiltros } from './filtros';

describe('filtros de movimientos', () => {
  it('sin filtros no viaja nada', () => {
    expect(aParametros(FILTROS_VACIOS)).toEqual({});
    expect(hayFiltros(FILTROS_VACIOS)).toBe(false);
  });
  it('solo viajan los que tienen valor, con el texto recortado', () => {
    const p = aParametros({ ...FILTROS_VACIOS, texto: '  cafe ', tipo: 'gasto', sin_categoria: true, con_sugerencia: true, desde: '2026-03-01' });
    expect(p).toEqual({ texto: 'cafe', tipo: 'gasto', sin_categoria: true, con_sugerencia: true, desde: '2026-03-01' });
    expect(hayFiltros({ ...FILTROS_VACIOS, texto: '   ' })).toBe(false);
  });
});
