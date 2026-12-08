import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';
import { presupuestoTamano } from './presupuesto-tamano.ts';

export default defineConfig({
  base: '/static/app/',
  plugins: [react(), tailwindcss(), presupuestoTamano()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    assetsInlineLimit: 0, // la CSP default-src 'self' bloquea data:
    manifest: true,
    modulePreload: { polyfill: false }, // sin código en línea ni polyfill adicional
    cssCodeSplit: true,
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/pruebas-setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
  },
});
