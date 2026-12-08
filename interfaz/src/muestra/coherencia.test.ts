import { describe, expect, it } from 'vitest';
import { distribucionMuestra, evolucionMuestra, reembolsosMuestra } from './datos';

/** Centavos exactos de una cadena decimal (BigInt: sin coma flotante). */
function centavos(d: string): bigint {
  const neg = d.startsWith('-');
  const [e = '0', f = ''] = d.replace('-', '').split('.');
  const c = BigInt(e) * 100n + BigInt(f.padEnd(2, '0').slice(0, 2));
  return neg ? -c : c;
}

describe('datos de muestra del resumen', () => {
  const diciembre = evolucionMuestra.meses[11];
  it('partes positivas menos reembolsos netos = gasto neto del mes', () => {
    const partes = distribucionMuestra.partes.map((p) => centavos(p.gasto)).reduce((a, b) => a + b, 0n);
    const fuera = reembolsosMuestra.map((r) => centavos(r.gasto)).reduce((a, b) => a + b, 0n); // negativos
    expect(diciembre?.gasto).toBeDefined();
    expect(partes + fuera).toBe(centavos(diciembre?.gasto ?? '0'));
    expect(distribucionMuestra.excluidas).toBe(reembolsosMuestra.length);
  });
  it('las participaciones suman 100,0 y cada una corresponde a su parte (±0,1)', () => {
    const decimas = distribucionMuestra.partes.map((p) => BigInt(p.participacion.replace('.', ''))).reduce((a, b) => a + b, 0n);
    expect(decimas).toBe(1000n);
    const total = distribucionMuestra.partes.map((p) => centavos(p.gasto)).reduce((a, b) => a + b, 0n);
    for (const p of distribucionMuestra.partes) {
      const esperado = (centavos(p.gasto) * 2000n + total) / (total * 2n);
      const dif = BigInt(p.participacion.replace('.', '')) - esperado;
      expect(dif >= -1n && dif <= 1n).toBe(true);
    }
  });
});
