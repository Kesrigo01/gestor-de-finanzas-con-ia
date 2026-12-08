import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { notificarPrivacidadCambiada, useVersionPrivacidad, versionPrivacidad } from './privacidad-version';

describe('versión de las palabras ocultas', () => {
  it('cada cambio sube la versión y avisa a quien la lea', () => {
    const { result } = renderHook(() => useVersionPrivacidad());
    const antes = result.current;
    act(() => notificarPrivacidadCambiada());
    expect(result.current).toBe(antes + 1);
    expect(versionPrivacidad()).toBe(antes + 1);
  });
});
