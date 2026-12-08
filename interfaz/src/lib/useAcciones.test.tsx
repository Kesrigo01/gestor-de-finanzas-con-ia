import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { diferido } from './ayudas-prueba';
import { useAcciones } from './useAcciones';

describe('useAcciones', () => {
  it('no lanza dos veces la misma acción mientras una está en curso', async () => {
    const { result } = renderHook(() => useAcciones());
    const d = diferido<string>();
    let n = 0;
    const accion = () => {
      n += 1;
      return d.p;
    };
    let primera!: Promise<string | undefined>;
    let segunda!: Promise<string | undefined>;
    act(() => {
      primera = result.current.ejecutar('a', accion);
      segunda = result.current.ejecutar('a', accion);
    });
    expect(n).toBe(1);
    expect(result.current.ocupada('a')).toBe(true);
    expect(result.current.ocupada('b')).toBe(false);
    await act(async () => d.ok('listo'));
    expect(await primera).toBe('listo');
    expect(await segunda).toBeUndefined();
    expect(result.current.ocupada('a')).toBe(false);
    await act(async () => {
      await result.current.ejecutar('a', accion); // ya se puede repetir
    });
    expect(n).toBe(2);
  });
  it('claves distintas son independientes', async () => {
    const { result } = renderHook(() => useAcciones());
    const a = diferido<null>();
    const b = diferido<null>();
    act(() => {
      void result.current.ejecutar('a', () => a.p);
      void result.current.ejecutar('b', () => b.p);
    });
    expect(result.current.hayOcupadas).toBe(true);
    await act(async () => {
      a.ok(null);
      b.ok(null);
    });
    expect(result.current.hayOcupadas).toBe(false);
  });
  it('tras desmontar no actualiza estado y libera la clave', async () => {
    const { result, unmount } = renderHook(() => useAcciones());
    const d = diferido<null>();
    act(() => {
      void result.current.ejecutar('a', () => d.p);
    });
    unmount();
    await act(async () => d.ok(null));
  });
});
