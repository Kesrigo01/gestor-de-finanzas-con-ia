import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { readFileSync } from 'node:fs';
import { defineConfig, type Plugin } from 'vite';

// publicDir está desactivado: se copia tema.js (script clásico) junto a la página de muestra.
const copiarTema = (): Plugin => ({
  name: 'copiar-tema',
  generateBundle() {
    this.emitFile({ type: 'asset', fileName: 'tema.js', source: readFileSync(new URL('./public/tema.js', import.meta.url)) });
  },
});

// Página de muestra SOLO de desarrollo: no forma parte del compilado de producción (vite.config.ts
// solo compila index.html). Se construye aparte, a una carpeta temporal, con datos sintéticos.
export default defineConfig({
  base: './',
  publicDir: false,
  plugins: [react(), tailwindcss(), copiarTema()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: {
    outDir: process.env.MUESTRA_OUT ?? 'dist-muestra',
    emptyOutDir: true,
    sourcemap: false,
    assetsInlineLimit: 0,
    rollupOptions: { input: fileURLToPath(new URL('./muestra.html', import.meta.url)) },
  },
});
