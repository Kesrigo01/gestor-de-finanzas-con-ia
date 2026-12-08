import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { useRecurso } from './recurso';

function diferido<T>() {
  let ok!: (v: T) => void;
  let ko!: (e: unknown) => void;
  const p = new Promise<T>((a, b) => {
    ok = a;
    ko = b;
  });
  return { p, ok, ko };
}

describe('useRecurso', () => {
  it('descarta la respuesta antigua si la clave cambió', async () => {
    const a = diferido<string>();
    const b = diferido<string>();
    const { result, rerender } = renderHook(({ k }) => useRecurso(k, () => (k === 'a' ? a.p : b.p)), {
      initialProps: { k: 'a' },
    });
    rerender({ k: 'b' });
    await act(async () => b.ok('B'));
    expect(result.current.datos).toBe('B');
    await act(async () => a.ok('A')); // llega tarde
    expect(result.current.datos).toBe('B');
    expect(result.current.estado).toBe('listo');
  });

  it('descarta la respuesta tras desmontar', async () => {
    const a = diferido<string>();
    const { result, unmount } = renderHook(() => useRecurso('a', () => a.p));
    unmount();
    await act(async () => a.ok('A'));
    expect(result.current.estado).toBe('cargando');
  });

  it('error, conserva datos previos y reintenta', async () => {
    let n = 0;
    const { result } = renderHook(() =>
      useRecurso('k', async () => {
        n += 1;
        if (n === 2) throw new Error('fallo');
        return `v${n}`;
      }),
    );
    await act(async () => {});
    expect(result.current.datos).toBe('v1');
    await act(async () => result.current.reintentar());
    expect(result.current.estado).toBe('error');
    expect(result.current.datos).toBe('v1');
    await act(async () => result.current.reintentar());
    expect(result.current).toMatchObject({ estado: 'listo', datos: 'v3' });
  });

  it('un reintento rápido gana a la petición anterior', async () => {
    const primera = diferido<string>();
    const segunda = diferido<string>();
    const cola = [primera, segunda];
    const { result } = renderHook(() => useRecurso('k', () => (cola.shift() as ReturnType<typeof diferido<string>>).p));
    act(() => result.current.reintentar());
    await act(async () => segunda.ok('segunda'));
    await act(async () => primera.ok('primera'));
    expect(result.current.datos).toBe('segunda');
  });
});
