import { describe, expect, it } from 'vitest';
import { construirConfig, LECTURA_INICIAL, PERFIL_INICIAL, validarPerfil, type FormPerfil } from './perfil-config';

const base: FormPerfil = { ...PERFIL_INICIAL, nombre: 'Banco', fecha: 'Fecha', desc: 'Detalle', valor: 'Valor' };

describe('perfil CSV', () => {
  it('valida lo obligatorio según el modo de importe', () => {
    expect(Object.keys(validarPerfil(PERFIL_INICIAL)).sort()).toEqual(['desc', 'fecha', 'nombre', 'valor']);
    expect(validarPerfil(base)).toEqual({});
    expect(Object.keys(validarPerfil({ ...base, modo: 'debito_credito' })).sort()).toEqual(['cre', 'deb']);
    expect(Object.keys(validarPerfil({ ...base, modo: 'importe_indicador' })).sort()).toEqual(['imp2', 'ind']);
    expect(validarPerfil({ ...base, formato: ' ' }).formato).toBeTruthy();
  });
  it('con encabezado las columnas van por nombre', () => {
    const c = construirConfig(LECTURA_INICIAL, { ...base, ref: 'Ref', trans: 'PAGO TARJETA\n\n  OTRO  ', invertir: true });
    expect(c.columnas).toEqual({ fecha: 'Fecha', descripcion: 'Detalle', referencia: 'Ref' });
    expect(c.modo_importe).toEqual({ modo: 'con_signo', columna: 'Valor', invertir_signo: true });
    expect(c.patrones_transferencia).toEqual(['PAGO TARJETA', 'OTRO']);
    expect(c.separador_miles).toBe('.');
    expect(c.formato_fecha).toBe('%d/%m/%Y');
  });
  it('sin encabezado las columnas van por índice y la referencia es opcional', () => {
    const c = construirConfig({ ...LECTURA_INICIAL, tiene_encabezado: false, filas_omitir: '2' }, { ...base, fecha: '0', desc: '1', valor: '2' });
    expect(c.columnas).toEqual({ fecha: 0, descripcion: 1 });
    expect(c.modo_importe).toMatchObject({ columna: 2 });
    expect(c.filas_omitir).toBe(2);
  });
  it('construye los tres modos y los miles vacíos son nulos', () => {
    expect(construirConfig(LECTURA_INICIAL, { ...base, modo: 'debito_credito', deb: 'D', cre: 'C', mil: '' }).modo_importe).toEqual({ modo: 'debito_credito', columna_debito: 'D', columna_credito: 'C' });
    const c = construirConfig(LECTURA_INICIAL, { ...base, modo: 'importe_indicador', imp2: 'V', ind: 'T', mil: '' });
    expect(c.modo_importe).toEqual({ modo: 'importe_indicador', columna: 'V', columna_indicador: 'T', valor_debito: 'D', valor_credito: 'C' });
    expect(c.separador_miles).toBeNull();
  });
});
