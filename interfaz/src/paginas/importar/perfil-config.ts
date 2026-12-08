import type { ConfigCsv } from '@/lib/tipos-api';

export type Modo = 'con_signo' | 'debito_credito' | 'importe_indicador';

export interface Lectura {
  codificacion: 'utf-8-sig' | 'cp1252' | 'latin-1';
  delimitador: string;
  comillas: string;
  filas_omitir: string;
  tiene_encabezado: boolean;
}

export const LECTURA_INICIAL: Lectura = { codificacion: 'utf-8-sig', delimitador: ',', comillas: '"', filas_omitir: '0', tiene_encabezado: true };

export interface FormPerfil {
  nombre: string;
  fecha: string;
  desc: string;
  ref: string;
  formato: string;
  dec: string;
  mil: string;
  modo: Modo;
  valor: string;
  invertir: boolean;
  deb: string;
  cre: string;
  imp2: string;
  ind: string;
  vd: string;
  vc: string;
  trans: string;
  unica: boolean;
}

export const PERFIL_INICIAL: FormPerfil = {
  nombre: '', fecha: '', desc: '', ref: '', formato: '%d/%m/%Y', dec: ',', mil: '.', modo: 'con_signo', valor: '', invertir: false,
  deb: '', cre: '', imp2: '', ind: '', vd: 'D', vc: 'C', trans: '', unica: false,
};

export type CampoPerfil = 'nombre' | 'fecha' | 'desc' | 'valor' | 'deb' | 'cre' | 'imp2' | 'ind' | 'formato';

/** Validación local previa al envío: las columnas obligatorias según el modo de importe. */
export function validarPerfil(f: FormPerfil): Partial<Record<CampoPerfil, string>> {
  const e: Partial<Record<CampoPerfil, string>> = {};
  if (!f.nombre.trim()) e.nombre = 'Escriba un nombre para el perfil.';
  if (!f.fecha) e.fecha = 'Elija la columna de la fecha.';
  if (!f.desc) e.desc = 'Elija la columna de la descripción.';
  if (!f.formato.trim()) e.formato = 'Escriba el formato de la fecha. Ejemplo: %d/%m/%Y';
  if (f.modo === 'con_signo' && !f.valor) e.valor = 'Elija la columna del importe.';
  if (f.modo === 'debito_credito') {
    if (!f.deb) e.deb = 'Elija la columna del débito.';
    if (!f.cre) e.cre = 'Elija la columna del crédito.';
  }
  if (f.modo === 'importe_indicador') {
    if (!f.imp2) e.imp2 = 'Elija la columna del importe.';
    if (!f.ind) e.ind = 'Elija la columna del indicador.';
  }
  return e;
}

export const parametrosLectura = (l: Lectura) => ({
  codificacion: l.codificacion,
  delimitador: l.delimitador || ',',
  comillas: l.comillas || '"',
  filas_omitir: Number(l.filas_omitir) || 0,
  tiene_encabezado: l.tiene_encabezado,
});

/** Valor de columna: el nombre si hay encabezado; si no, el índice. */
const columna = (v: string, conEncabezado: boolean): string | number => (conEncabezado ? v : Number(v));

export function construirConfig(l: Lectura, f: FormPerfil): ConfigCsv {
  const enc = l.tiene_encabezado;
  const modo_importe: ConfigCsv['modo_importe'] =
    f.modo === 'con_signo'
      ? { modo: 'con_signo', columna: columna(f.valor, enc), invertir_signo: f.invertir }
      : f.modo === 'debito_credito'
        ? { modo: 'debito_credito', columna_debito: columna(f.deb, enc), columna_credito: columna(f.cre, enc) }
        : { modo: 'importe_indicador', columna: columna(f.imp2, enc), columna_indicador: columna(f.ind, enc), valor_debito: f.vd, valor_credito: f.vc };
  return {
    ...parametrosLectura(l),
    columnas: { fecha: columna(f.fecha, enc), descripcion: columna(f.desc, enc), ...(f.ref ? { referencia: columna(f.ref, enc) } : {}) },
    formato_fecha: f.formato.trim(),
    separador_decimal: f.dec,
    separador_miles: f.mil || null,
    modo_importe,
    referencia_unica: f.unica,
    patrones_transferencia: f.trans.split('\n').map((x) => x.trim()).filter(Boolean),
  };
}
