import { describe, expect, it } from 'vitest';
import type { Fila } from '@/lib/tipos-api';
import { aprobacionDeImportacion, filasParaIA, textosAprobados, type FilaIA } from './aprobacion';

const fila = (numero: number, texto: string | null, tipo: string | null): Fila =>
  ({ numero, texto_ia: texto, tipo, estado: 'nueva', accion: null, descripcion: texto, enviar_ia: true, error_codigo: null, fecha: null, importe: null, transaccion_candidata_id: null });

const filas: FilaIA[] = [
  { numero: 1, texto: 'COMPRA UNO', naturaleza: 'gasto' },
  { numero: 2, texto: 'COMPRA UNO', naturaleza: 'gasto' },
  { numero: 3, texto: 'COMPRA UNO', naturaleza: 'ingreso' },
  { numero: 4, texto: 'OTRA', naturaleza: 'gasto' },
];
const cats = [{ nombre: 'Alimentación', naturaleza: 'gasto' as const }];

describe('aprobación de la importación', () => {
  it('solo cuentan las filas con texto para la IA, gastos e ingresos', () => {
    expect(filasParaIA([fila(1, 'A', 'gasto'), fila(2, null, 'gasto'), fila(3, 'B', 'transferencia'), fila(4, 'C', null), fila(5, 'D', 'ingreso')]))
      .toEqual([{ numero: 1, texto: 'A', naturaleza: 'gasto' }, { numero: 5, texto: 'D', naturaleza: 'ingreso' }]);
  });
  it('sin marcas no se aprueba nada, ni categorías', () => {
    expect(aprobacionDeImportacion(filas, new Set(), cats)).toEqual({ textos_ia: [], categorias_ia: [] });
  });
  it('un texto repetido solo se aprueba si todas sus filas están marcadas', () => {
    expect(textosAprobados(filas, new Set([1]))).toEqual([]);
    expect(textosAprobados(filas, new Set([1, 2]))).toEqual([{ texto: 'COMPRA UNO', naturaleza: 'gasto' }]);
  });
  it('la identidad de un texto es naturaleza + texto', () => {
    expect(textosAprobados(filas, new Set([3]))).toEqual([{ texto: 'COMPRA UNO', naturaleza: 'ingreso' }]);
  });
  it('con textos aprobados viajan exactamente las categorías mostradas', () => {
    expect(aprobacionDeImportacion(filas, new Set([4]), cats)).toEqual({ textos_ia: [{ texto: 'OTRA', naturaleza: 'gasto' }], categorias_ia: cats });
  });
  it('una marca de una fila inexistente no aprueba nada', () => {
    expect(textosAprobados(filas, new Set([99]))).toEqual([]);
  });
});
