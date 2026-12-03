// Formato de presentación en es-CO. Nunca se suma ni se calcula aquí: solo se muestra.
const entera = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', minimumFractionDigits: 0, maximumFractionDigits: 0 });
const centavos = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', minimumFractionDigits: 2, maximumFractionDigits: 2 });
const decimal1 = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const UTC = { timeZone: 'UTC' };

// Intl acepta la cadena decimal tal cual, sin pasar por coma flotante.
export const cop = (importe) => (importe === null || importe === undefined ? '—' : (importe.endsWith('.00') ? entera : centavos).format(importe));
export const pct = (valor) => `${decimal1.format(valor)} %`;
export const esCero = (cadena) => /^-?0+(\.0+)?$/.test(cadena);
export const esNegativo = (cadena) => cadena.startsWith('-') && !esCero(cadena);

function partesMes(mes) {
  const [a, m] = mes.split('-').map(Number);
  return new Date(Date.UTC(a, m - 1, 1));
}
export const mesLargo = (mes) => partesMes(mes).toLocaleDateString('es-CO', { ...UTC, month: 'long', year: 'numeric' });
export const mesCorto = (mes) => partesMes(mes).toLocaleDateString('es-CO', { ...UTC, month: 'short', year: '2-digit' });
export function fecha(iso) {
  const [a, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(a, m - 1, d)).toLocaleDateString('es-CO', { ...UTC, day: '2-digit', month: 'short', year: 'numeric' });
}

export function mesActual() {
  const p = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Bogota', year: 'numeric', month: '2-digit' })
    .formatToParts(new Date());
  const v = (t) => p.find((x) => x.type === t).value;
  return `${v('year')}-${v('month')}`;
}

export function sumarMeses(mes, n) {
  const [a, m] = mes.split('-').map(Number);
  const t = a * 12 + (m - 1) + n;
  return `${String(Math.floor(t / 12)).padStart(4, '0')}-${String((t % 12) + 1).padStart(2, '0')}`;
}

export const IMPORTE_RE = /^-?\d{1,16}(\.\d{1,2})?$/;

export const plural = (n, uno, otros) => `${n} ${n === 1 ? uno : otros}`;
// AAAA-MM con año razonable (la API rechaza lo demás con 422).
export function mesValido(texto) {
  const m = /^(\d{4})-(0[1-9]|1[0-2])$/.exec(texto || '');
  return Boolean(m) && Number(m[1]) >= 2000 && Number(m[1]) <= 2100;
}
