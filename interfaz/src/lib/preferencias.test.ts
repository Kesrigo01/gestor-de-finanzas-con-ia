import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  aplicar, CLAVE_PALETA, CLAVE_TEMA, guardarPaleta, guardarTema, leerPaleta, leerTema, suscribir,
} from './preferencias';

function simularSistema(oscuro: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: oscuro && q.includes('dark'), media: q,
    addEventListener: () => {}, removeEventListener: () => {},
  }));
}

beforeEach(() => {
  localStorage.clear();
  simularSistema(false);
});
afterEach(() => vi.unstubAllGlobals());

describe('preferencias', () => {
  it('valores por defecto: sistema y mono', () => {
    expect([leerTema(), leerPaleta()]).toEqual(['sistema', 'mono']);
  });
  it('ignora valores inválidos', () => {
    localStorage.setItem(CLAVE_TEMA, 'neón');
    localStorage.setItem(CLAVE_PALETA, '<script>');
    expect([leerTema(), leerPaleta()]).toEqual(['sistema', 'mono']);
  });
  it('tolera almacenamiento bloqueado', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('bloqueado'); });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('bloqueado'); });
    expect(leerTema()).toBe('sistema');
    expect(() => guardarTema('oscuro')).not.toThrow();
    vi.restoreAllMocks();
  });
  it('guardar fija los atributos de <html>', () => {
    guardarTema('oscuro');
    guardarPaleta('sage');
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');
    expect(document.documentElement).toHaveAttribute('data-palette', 'sage');
    expect(localStorage.getItem(CLAVE_TEMA)).toBe('oscuro');
  });
  it('sistema sigue la preferencia del sistema', () => {
    simularSistema(true);
    aplicar('sistema', 'pastel');
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');
  });
  it('sincroniza con el evento storage', () => {
    const avisar = vi.fn();
    const baja = suscribir(avisar);
    localStorage.setItem(CLAVE_TEMA, 'oscuro');
    window.dispatchEvent(new StorageEvent('storage', { key: CLAVE_TEMA }));
    expect(avisar).toHaveBeenCalledTimes(1);
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');
    window.dispatchEvent(new StorageEvent('storage', { key: 'otra' }));
    expect(avisar).toHaveBeenCalledTimes(1);
    baja();
  });
});
