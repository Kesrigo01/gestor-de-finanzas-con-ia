import { describe, expect, it } from 'vitest';
import { formatearUSD } from './usd';

describe('formatearUSD', () => {
  it('formatea la cadena decimal del servidor en es-CO', () => {
    expect(formatearUSD('0.0012')).toMatch(/US\$/);
    expect(formatearUSD('0.0012')).toContain('0,0012');
    expect(formatearUSD('5')).toContain('5,00');
  });
});
