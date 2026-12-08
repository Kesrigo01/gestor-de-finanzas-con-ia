import { afterEach, describe, expect, it, vi } from 'vitest';
import { pagina, simularApi } from './ayudas-prueba';
import { todas } from './lista';

afterEach(() => vi.unstubAllGlobals());

describe('todas', () => {
  it('recorre todas las páginas por cursor, de 200 en 200', async () => {
    const api = simularApi({
      'GET /cuentas': (l: { query: URLSearchParams }) =>
        l.query.get('cursor') === 'p2' ? pagina([{ n: 3 }], null) : l.query.get('cursor') === 'p1' ? pagina([{ n: 2 }], 'p2') : pagina([{ n: 1 }], 'p1'),
    });
    expect(await todas('/cuentas')).toEqual([{ n: 1 }, { n: 2 }, { n: 3 }]);
    expect(api.llamadas.map((l) => l.query.get('limite'))).toEqual(['200', '200', '200']);
    expect(api.llamadas.map((l) => l.query.get('cursor'))).toEqual([null, 'p1', 'p2']);
  });
  it('pasa los filtros', async () => {
    const api = simularApi({ 'GET /reglas': pagina([]) });
    await todas('/reglas', { estado: 'error' });
    expect(api.llamadas[0]?.query.get('estado')).toBe('error');
  });
});
