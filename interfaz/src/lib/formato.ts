/**
 * Formato es-CO a partir de cadenas decimales del servidor.
 * Nunca se convierte a número: se opera sobre los dígitos del texto, sin sumar ni promediar.
 */

declare const marcaDinero: unique symbol;
/** Cadena decimal exacta del servidor, p. ej. "-1234567.80". Sin operaciones aritméticas. */
export type Dinero = string & { readonly [marcaDinero]: true };

const DECIMAL = /^(-?)(\d+)(?:\.(\d+))?$/;
const NBSP = '\u00a0';

export function esDecimal(valor: unknown): valor is string {
  return typeof valor === 'string' && DECIMAL.test(valor);
}

export function comoDinero(valor: string): Dinero {
  if (!esDecimal(valor)) throw new TypeError('Importe decimal no válido');
  return valor as Dinero;
}

interface Partes {
  negativo: boolean;
  entera: string;
  fraccion: string;
}

function partir(valor: string): Partes {
  const m = DECIMAL.exec(valor);
  if (!m) throw new TypeError('Valor decimal no válido');
  return { negativo: m[1] === '-', entera: (m[2] ?? '0').replace(/^0+(?=\d)/, ''), fraccion: m[3] ?? '' };
}

/** Redondea a `n` decimales (mitad hacia afuera de cero) sobre los dígitos del texto. */
function redondear({ negativo, entera, fraccion }: Partes, n: number): Partes {
  if (fraccion.length <= n) return { negativo, entera, fraccion: fraccion.padEnd(n, '0') };
  const sube = (fraccion.charCodeAt(n) ?? 48) >= 53; // '5'
  let digitos = (entera + fraccion.slice(0, n)).split('');
  if (sube) {
    let i = digitos.length - 1;
    while (i >= 0) {
      if (digitos[i] === '9') {
        digitos[i] = '0';
        i -= 1;
      } else {
        digitos[i] = String(Number(digitos[i]) + 1); // dígito suelto, no un importe
        break;
      }
    }
    if (i < 0) digitos = ['1', ...digitos];
  }
  const corte = digitos.length - n;
  return { negativo, entera: digitos.slice(0, corte).join('') || '0', fraccion: digitos.slice(corte).join('') };
}

function agrupar(entera: string): string {
  return entera.replace(/\B(?=(\d{3})+$)/g, '.');
}

function numeroEs({ negativo, entera, fraccion }: Partes): string {
  const esCero = /^0*$/.test(entera + fraccion);
  const cuerpo = agrupar(entera) + (fraccion ? ',' + fraccion : '');
  return (negativo && !esCero ? '-' : '') + cuerpo;
}

/** "-1234567.8" -> "-$ 1.234.567,80". `decimales` por defecto 2 (COP en la API usa centavos). */
export function formatearCOP(valor: Dinero | string, decimales: 0 | 2 = 2): string {
  const p = redondear(partir(valor), decimales);
  const texto = numeroEs({ ...p, negativo: p.negativo });
  return texto.startsWith('-') ? `-$${NBSP}${texto.slice(1)}` : `$${NBSP}${texto}`;
}

/** Decimal con separador es-CO, sin símbolo: "1234.5" -> "1.234,5". */
export function formatearNumero(valor: string, decimales?: number): string {
  const p = partir(valor);
  return numeroEs(decimales === undefined ? p : redondear(p, decimales));
}

/** Un valor que ya es porcentaje ("12.54" -> "12,5 %"). */
export function formatearPorcentaje(valor: string, decimales = 1): string {
  return `${formatearNumero(valor, decimales)}${NBSP}%`;
}

/** Una fracción 0–1 ("0.873" -> "87 %"): corre la coma dos lugares sobre el texto. */
export function formatearFraccionComoPorcentaje(fraccion: string, decimales = 0): string {
  const { negativo, entera, fraccion: f } = partir(fraccion);
  const relleno = f.padEnd(2, '0');
  const desplazada = `${negativo ? '-' : ''}${entera}${relleno.slice(0, 2)}${relleno.length > 2 ? '.' + relleno.slice(2) : ''}`;
  return formatearPorcentaje(desplazada, decimales);
}

// ---- Fechas ----

const MESES = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
];
const MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];

export const ZONA = 'America/Bogota';

function mesDe(n: number): number {
  if (n < 1 || n > 12) throw new RangeError('Mes fuera de rango');
  return n - 1;
}

/** "2026-12-03" -> "3 dic 2026" (o "3 de diciembre de 2026" con `largo`). Fecha de calendario, sin zona. */
export function formatearFecha(iso: string, largo = false): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) throw new TypeError('Fecha ISO no válida');
  const [anio, mes, dia] = [Number(m[1]), mesDe(Number(m[2])), Number(m[3])];
  const real = new Date(Date.UTC(anio, mes, dia));
  if (real.getUTCMonth() !== mes || real.getUTCDate() !== dia) throw new RangeError('Fecha inexistente');
  return largo ? `${dia} de ${MESES[mes]} de ${anio}` : `${dia} ${MESES_CORTOS[mes]} ${anio}`;
}

/** "2026-12" -> "dic". */
export function formatearMesCorto(mesIso: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(mesIso);
  if (!m) throw new TypeError('Mes no válido');
  return MESES_CORTOS[mesDe(Number(m[2]))] ?? '';
}

export const DIAS_CORTOS = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom'] as const;
export const DIAS_LARGOS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'] as const;

/** "-12.5" -> "baja", "0" -> "igual", "3" -> "sube". Solo mira el signo del texto. */
export function sentidoDecimal(valor: string): 'sube' | 'baja' | 'igual' {
  const { negativo, entera, fraccion } = partir(valor);
  if (/^0*$/.test(entera + fraccion)) return 'igual';
  return negativo ? 'baja' : 'sube';
}

/** Valor absoluto de una cadena decimal (quita el signo, sin aritmética). */
export function sinSigno(valor: string): string {
  return valor.startsWith('-') ? valor.slice(1) : valor;
}

/** "2026-12" -> "diciembre de 2026". */
export function formatearMes(mesIso: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(mesIso);
  if (!m) throw new TypeError('Mes no válido');
  return `${MESES[mesDe(Number(m[2]))]} de ${m[1]}`;
}

/** Instante ISO con zona (p. ej. "...Z") -> "3 dic 2026, 8:05 p. m." en America/Bogota. */
export function formatearFechaHora(instante: string): string {
  const fecha = new Date(instante);
  if (Number.isNaN(fecha.getTime())) throw new TypeError('Instante no válido');
  const partes = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: 'numeric', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(fecha).map((p) => [p.type, p.value]),
  );
  const hora24 = Number(partes.hour);
  const sufijo = hora24 >= 12 ? 'p.\u00a0m.' : 'a.\u00a0m.';
  const hora12 = hora24 % 12 === 0 ? 12 : hora24 % 12;
  const dia = `${partes.year}-${partes.month}-${partes.day}`;
  return `${formatearFecha(dia)}, ${hora12}:${partes.minute}\u00a0${sufijo}`;
}
