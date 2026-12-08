import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const RAIZ = join(import.meta.dirname, '..');
function archivos(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? archivos(p) : [p];
  });
}
const prod = archivos(join(RAIZ, 'src')).filter((f) => /\.(tsx?|css)$/.test(f) && !/\.test\.|pruebas-setup|[\\/]muestra[\\/]/.test(f));

const PROHIBIDO: Array<[RegExp, string]> = [
  [/dangerouslySetInnerHTML|\.innerHTML\s*=|\.outerHTML\s*=/, 'HTML sin escapar'],
  [/\beval\(|new Function\(/, 'ejecución dinámica'],
  [/popLayout|animateView/, 'APIs de motion que inyectan <style>'],
  [/<style[\s>]/, 'etiqueta <style>'],
  [/setAttribute\(\s*['"]style|\.cssText/, 'estilo en línea por atributo o cssText (bloqueado por la CSP)'],
  [/parseFloat|toFixed\(/, 'aritmética de coma flotante sobre importes'],
  [/\.reduce\(/, 'reduce sobre importes (el navegador no suma)'],
  [/https?:\/\/(?!www\.w3\.org|21st\.dev|ui\.shadcn\.com)/, 'URL externa'],
  [/@import\s+url|url\(\s*['"]?(https?:|data:)/, 'recurso externo o data: en CSS'],
];

describe('fuentes de producción', () => {
  it('encuentra archivos', () => expect(prod.length).toBeGreaterThan(20));
  for (const [re, motivo] of PROHIBIDO) {
    it(`sin ${motivo}`, () => {
      const malos = prod.filter((f) => re.test(readFileSync(f, 'utf8').replace(/^\s*(\/\/|\*|\/\*).*$/gm, '')));
      // geometría: único sitio con .reduce sobre porcentajes (reparto de ángulos), documentado en el archivo
      const permitidos = re.source.includes('reduce') ? malos.filter((f) => !/geometria|dona\.tsx/.test(f)) : malos;
      expect(permitidos.map((f) => f.replace(RAIZ, ''))).toEqual([]);
    });
  }
  it('index.html sin estilos ni scripts en línea', () => {
    const html = readFileSync(join(RAIZ, 'index.html'), 'utf8');
    expect(html).not.toMatch(/<style|style=|<script(?![^>]*\ssrc=)[^>]*>\s*\S|\son\w+=/);
  });
  it('la muestra no se importa desde producción', () => {
    const quien = prod.filter((f) => /from '(@|\.{1,2})\/(src\/)?muestra/.test(readFileSync(f, 'utf8')));
    expect(quien).toEqual([]);
  });
});
