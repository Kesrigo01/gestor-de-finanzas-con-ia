import { enviar, mensajeError, todas } from './api.js';
import { mesActual, mesLargo, mesValido } from './formato.js';
import { $, aviso, bloqueando, el, errorCampo, estadoCargando, estadoError, estadoVacio, ocultarEstado, vaciar } from './ui.js';

const estado = $('estado');
const lista = $('lista');
const cuerpo = $('tabla').tBodies[0];
const entrada = $('mes');
let mes = new URLSearchParams(location.search).get('mes');
if (!mesValido(mes)) mes = mesActual();
let secuencia = 0;

async function cargar() {
  const mi = ++secuencia;
  entrada.value = mes;
  errorCampo('mes', '');
  history.replaceState(null, '', `?mes=${mes}`);
  lista.hidden = true;
  estadoCargando(estado);
  try {
    const [cats, pres] = await Promise.all([todas('/categorias'), todas('/presupuestos', { mes })]);
    if (mi !== secuencia) return;
    const por = new Map(pres.map((p) => [p.categoria_id, p.importe]));
    // Activas de gasto, y también las desactivadas que ya tienen presupuesto este mes.
    const gasto = cats.filter((c) => c.naturaleza === 'gasto' && (c.activa || por.has(c.id)));
    if (!gasto.length) {
      estadoVacio(estado, 'No hay categorías de gasto activas', 'Cree o active una categoría de gasto para fijarle presupuesto.', el('a', { clase: 'btn primario', href: '/categorias', texto: 'Ir a categorías' }));
      return;
    }
    ocultarEstado(estado);
    lista.hidden = false;
    vaciar(cuerpo).append(...gasto.map((c) => fila(c, por.get(c.id))));
    $('anuncio').textContent = `Presupuestos de ${mesLargo(mes)} cargados.`;
  } catch (e) {
    if (mi === secuencia) estadoError(estado, e, cargar);
  }
}

function fila(c, importe) {
  const id = `imp-${c.id}`;
  const input = el('input', { type: 'text', id, inputmode: 'decimal', autocomplete: 'off', value: importe ?? '', 'aria-label': `Presupuesto de ${c.nombre} para ${mesLargo(mes)}` });
  const err = el('p', { clase: 'error-campo', id: `e-${id}`, hidden: true });
  const boton = el('button', { type: 'button', clase: 'btn chico', texto: 'Guardar', 'aria-label': `Guardar presupuesto de ${c.nombre}` });
  boton.addEventListener('click', () => bloqueando(boton, async () => {
    errorCampo(id, '');
    const v = input.value.trim();
    if (!/^\d{1,16}(\.\d{1,2})?$/.test(v)) {
      errorCampo(id, 'Escriba un importe positivo con punto decimal (0 si no quiere tope).');
      input.focus();
      return;
    }
    try {
      const r = await enviar('PUT', `/presupuestos/${c.id}/${mes}`, { importe: v });
      input.value = r.importe;
      aviso(`Presupuesto de ${c.nombre} guardado.`);
    } catch (e) {
      errorCampo(id, mensajeError(e));
    }
  }));
  return el('tr', {}, el('th', { scope: 'row', texto: c.activa ? c.nombre : `${c.nombre} (desactivada)` }), el('td', {}, input, err), el('td', {}, boton));
}

entrada.addEventListener('change', () => {
  if (!mesValido(entrada.value)) {
    errorCampo('mes', 'Escriba el mes con formato AAAA-MM y un año entre 2000 y 2100. Ejemplo: 2026-03.');
    return;
  }
  mes = entrada.value;
  cargar();
});
cargar();
