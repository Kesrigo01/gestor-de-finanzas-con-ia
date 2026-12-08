import { afterEach, describe, expect, it, vi } from 'vitest';
import { pagina, simularApi } from '@/lib/ayudas-prueba';
import type { Consumo } from '@/lib/tipos-api';
import { claveTexto, cuerpoConIA, puedeEnviar, recolectar, textoBotonIA, type PreviaLocal } from './previa';

afterEach(() => vi.unstubAllGlobals());

const consumo = { ia_habilitada: true, estado: 'activa' } as Consumo;
const previa = (extra: Partial<PreviaLocal> = {}): PreviaLocal => ({
  ids: ['a'], reclasificar: false, items: [{ texto: 'TIENDA UNO', naturaleza: 'gasto', movimientos: 2 }, { texto: 'TIENDA UNO', naturaleza: 'ingreso', movimientos: 1 }],
  categorias: [{ nombre: 'Alimentación', naturaleza: 'gasto' }], categorias_omitidas: 0, resueltos_sin_ia: 0, sin_envio: 0, ia_estado: null, consumo, truncado: false, version: 0, ...extra,
});

describe('previa de clasificación', () => {
  it('el envío exige IA activa, textos y categorías que mostrar', () => {
    expect(puedeEnviar(previa())).toBe(true);
    expect(puedeEnviar(previa({ ia_estado: 'tope_agotado' }))).toBe(false);
    expect(puedeEnviar(previa({ items: [] }))).toBe(false);
    expect(puedeEnviar(previa({ categorias: [] }))).toBe(false);
    expect(puedeEnviar(previa({ consumo: { ...consumo, estado: 'bloqueada' } as Consumo }))).toBe(false);
    expect(puedeEnviar(previa({ consumo: { ...consumo, ia_habilitada: false } as Consumo }))).toBe(false);
  });
  it('sin marcas no viaja ningún texto ni categoría', () => {
    expect(cuerpoConIA(previa(), new Set())).toEqual({ textos: [], categorias: [] });
  });
  it('viaja exactamente lo marcado de la lista mostrada, con las categorías mostradas', () => {
    const p = previa();
    expect(cuerpoConIA(p, new Set([claveTexto(p.items[1] as never)]))).toEqual({
      textos: [{ texto: 'TIENDA UNO', naturaleza: 'ingreso' }], categorias: [{ nombre: 'Alimentación', naturaleza: 'gasto' }],
    });
  });
  it('una marca ajena a la lista mostrada no se envía', () => {
    expect(cuerpoConIA(previa(), new Set([claveTexto({ naturaleza: 'gasto', texto: 'OTRO TEXTO' })])).textos).toEqual([]);
  });
  it('el botón dice cuántos textos envía', () => {
    expect(textoBotonIA(0)).toBe('Marque al menos un texto para enviar');
    expect(textoBotonIA(1)).toBe('Enviar 1 texto marcado y clasificar');
    expect(textoBotonIA(3)).toBe('Enviar 3 textos marcados y clasificar');
  });
});

describe('recolectar', () => {
  const t = (id: string, extra: Record<string, unknown> = {}) => ({ id, tipo: 'gasto', categoria_id: null, origen_categoria: 'ninguna', ...extra });
  it('salta transferencias y manuales y respeta el tope de 500', async () => {
    simularApi({ 'GET /transacciones': pagina([t('1'), t('2', { tipo: 'transferencia' }), t('3', { categoria_id: 'x', origen_categoria: 'manual' }), t('4')]) });
    expect(await recolectar(true, () => true)).toEqual({ ids: ['1', '4'], truncado: false });
    const muchas = Array.from({ length: 200 }, (_, i) => t(String(i)));
    simularApi({ 'GET /transacciones': (l: { query: URLSearchParams }) => pagina(muchas, l.query.get('cursor') === 'x' ? 'y' : 'x') });
    const r = await recolectar(true, () => true);
    expect(r?.ids).toHaveLength(500);
    expect(r?.truncado).toBe(true);
  });
  it('sin reclasificar solo toma los sin categoría', async () => {
    simularApi({ 'GET /transacciones': pagina([t('1'), t('2', { categoria_id: 'c', origen_categoria: 'regla' })]) });
    expect((await recolectar(false, () => true))?.ids).toEqual(['1']);
    expect((await recolectar(true, () => true))?.ids).toEqual(['1', '2']);
  });
  it('si la pantalla ya no sigue, se detiene', async () => {
    simularApi({ 'GET /transacciones': pagina([t('1')]) });
    expect(await recolectar(false, () => false)).toBeNull();
  });
});
