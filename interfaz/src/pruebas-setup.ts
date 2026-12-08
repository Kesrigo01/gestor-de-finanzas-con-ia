import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

afterEach(cleanup);

class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= RO as unknown as typeof ResizeObserver;

/** matchMedia con movimiento reducido configurable: `window.__reducir = true` antes de renderizar. */
declare global {
  interface Window { __reducir?: boolean }
}
if (!window.matchMedia) {
  window.matchMedia = ((q: string) => ({
    matches: q.includes('prefers-reduced-motion') ? Boolean(window.__reducir) : false,
    media: q, onchange: null,
    addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {}, dispatchEvent: () => false,
  })) as typeof window.matchMedia;
}

// jsdom no implementa <dialog>.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.setAttribute('open', ''); };
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.removeAttribute('open');
  this.dispatchEvent(new Event('close'));
};
vi.stubGlobal('scrollTo', () => {});
