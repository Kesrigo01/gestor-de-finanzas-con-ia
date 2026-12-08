import { gzipSync } from 'node:zlib';
import type { Plugin } from 'vite';

/** Presupuesto gzip del diseño visual §6; la construcción falla si se supera. */
export const PRESUPUESTO_KB = {
  jsInicial: 150,
  jsPorRuta: 40,
  css: 25,
} as const;

interface PiezaBundle { type: string; fileName: string; code?: string; source?: string | Uint8Array; isEntry?: boolean; imports?: string[] }

const kb = (b: number) => b / 1024;
const gz = (x: string | Uint8Array | undefined) => gzipSync(x ?? '').length;

export function presupuestoTamano(): Plugin {
  return {
    name: 'presupuesto-tamano',
    apply: 'build',
    generateBundle(_, bundle) {
      const piezas = Object.values(bundle) as PieceLike[];
      const porNombre = new Map(piezas.map((p) => [p.fileName, p]));
      const entrada = piezas.find((p) => p.type === 'chunk' && p.isEntry);
      const errores: string[] = [];

      // JS inicial: el chunk de entrada y todo lo que importa de forma estática.
      const inicial = new Set<string>();
      const visitar = (nombre: string) => {
        if (inicial.has(nombre)) return;
        inicial.add(nombre);
        for (const i of porNombre.get(nombre)?.imports ?? []) visitar(i);
      };
      if (entrada) visitar(entrada.fileName);
      const jsInicial = [...inicial].reduce((a, n) => a + gz(porNombre.get(n)?.code), 0);
      if (kb(jsInicial) > PRESUPUESTO_KB.jsInicial) errores.push(`JS inicial ${kb(jsInicial).toFixed(1)} KB gzip > ${PRESUPUESTO_KB.jsInicial}`);

      for (const p of piezas) {
        if (p.type !== 'chunk' || inicial.has(p.fileName)) continue;
        const t = gz(p.code);
        if (kb(t) > PRESUPUESTO_KB.jsPorRuta) errores.push(`${p.fileName}: ${kb(t).toFixed(1)} KB gzip > ${PRESUPUESTO_KB.jsPorRuta}`);
      }
      const css = piezas.filter((p) => p.fileName.endsWith('.css')).reduce((a, p) => a + gz(p.source), 0);
      if (kb(css) > PRESUPUESTO_KB.css) errores.push(`CSS ${kb(css).toFixed(1)} KB gzip > ${PRESUPUESTO_KB.css}`);

      this.info(`Tamaño gzip: JS inicial ${kb(jsInicial).toFixed(1)} KB (máx. ${PRESUPUESTO_KB.jsInicial}), CSS ${kb(css).toFixed(1)} KB (máx. ${PRESUPUESTO_KB.css})`);
      if (errores.length) this.error(`Presupuesto de tamaño superado:\n  ${errores.join('\n  ')}`);
    },
  };
}

type PieceLike = PiezaBundle;
