import { describe, expect, it } from 'vitest';
import { DOCK, MAS, MAS_MOVIL, PAGINAS, PESTANAS, paginaDe } from './navegacion';

describe('navegación: Consejos en las pestañas principales', () => {
  it('está en la barra principal y no repetida en «Más» ni en la hoja móvil', () => {
    expect(PESTANAS).toContain('consejos');
    expect(MAS).not.toContain('consejos');
    expect(MAS_MOVIL).not.toContain('consejos');
    expect(paginaDe('/consejos')?.id).toBe('consejos');
  });

  it('cada página es alcanzable: pestañas, «Más» o dock móvil (inicio, movimientos y consejos)', () => {
    const dockMovil = ['resumen', 'movimientos', 'consejos'];
    for (const id of Object.keys(PAGINAS)) {
      const alcanzableEscritorio = [...PESTANAS, ...MAS].includes(id as never);
      const alcanzableMovil = [...dockMovil, ...MAS_MOVIL].includes(id);
      expect({ id, alcanzableEscritorio, alcanzableMovil }).toEqual({ id, alcanzableEscritorio: true, alcanzableMovil: true });
    }
    expect(DOCK).not.toContain('consejos');
  });
});
