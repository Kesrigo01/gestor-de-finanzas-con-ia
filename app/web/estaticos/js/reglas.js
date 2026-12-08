import { enviar, mensajeError, todas } from './api.js';
import { plural } from './formato.js';
import {
  $, abrirDialogo, apilar, aviso, bloqueando, cerrarDialogo, el, errorCampo, estadoCargando, estadoError,
  estadoVacio, limpiarErrores, ocultarEstado, opciones, vaciar,
} from './ui.js';

const estado = $('estado');
const lista = $('lista');
const cuerpo = $('tabla').tBodies[0];
const TIPOS = { exacto: 'Exacto', prefijo: 'Empieza con', contiene: 'Contiene' };
const ORDEN_TIPO = { exacto: 0, prefijo: 1, contiene: 2 };
const ORIGENES = { usuario: 'Creada por usted', correccion: 'De una corrección' };
let categorias = [];
let borrando = null;
let origenFoco = null;
let secuencia = 0;
let foco = null; // [id, accion] a enfocar tras recargar

const nombreCategoria = (id) => categorias.find((c) => c.id === id)?.nombre ?? '(categoría desconocida)';

// Mismo orden de precedencia que aplica el servidor (arquitectura §6).
function precedencia(a, b) {
  return (a.origen === 'correccion' ? 0 : 1) - (b.origen === 'correccion' ? 0 : 1)
    || ORDEN_TIPO[a.tipo_patron] - ORDEN_TIPO[b.tipo_patron]
    || a.prioridad - b.prioridad
    || b.patron.length - a.patron.length
    || (a.id < b.id ? -1 : 1);
}

function fila(r) {
  const rotulo = `«${r.patron}»`;
  return el('tr', { clase: r.activa ? '' : 'anulada' },
    el('th', { scope: 'row', clase: 'desc', texto: r.patron }),
    el('td', { texto: TIPOS[r.tipo_patron] }),
    el('td', { texto: nombreCategoria(r.categoria_id) }),
    el('td', { texto: ORIGENES[r.origen] }),
    el('td', { clase: 'num', texto: String(r.prioridad) }),
    el('td', {}, el('span', { clase: `etiqueta ${r.activa ? '' : 'aviso'}`, texto: r.activa ? 'Activa' : 'Inactiva' })),
    el('td', {}, el('div', { clase: 'acciones' },
      el('button', { type: 'button', clase: 'btn chico', texto: r.activa ? 'Desactivar' : 'Activar', 'data-id': r.id, 'data-accion': 'alternar', 'aria-label': `${r.activa ? 'Desactivar' : 'Activar'} la regla ${rotulo}`, onclick: (ev) => alternar(r, ev.currentTarget) }),
      el('button', { type: 'button', clase: 'btn chico peligro', texto: 'Eliminar', 'data-id': r.id, 'data-accion': 'eliminar', 'aria-label': `Eliminar la regla ${rotulo}`, onclick: (ev) => abrirBorrar(r, ev.currentTarget) }))));
}

async function cargar() {
  const mi = ++secuencia; // una respuesta antigua nunca pisa a la más reciente
  estadoCargando(estado, 'Cargando reglas…');
  lista.hidden = true;
  try {
    const reglas = await todas('/reglas');
    if (mi !== secuencia) return;
    if (!reglas.length) {
      estadoVacio(estado, 'Todavía no hay reglas', 'Cree una arriba, o corrija la categoría de un movimiento y se creará una regla sola.');
      return;
    }
    ocultarEstado(estado);
    lista.hidden = false;
    vaciar(cuerpo).append(...reglas.sort(precedencia).map(fila));
    apilar($('tabla'));
    if (foco) {
      const [id, accion] = foco;
      foco = null;
      (cuerpo.querySelector(`[data-id="${id}"][data-accion="${accion}"]`) || cuerpo.querySelector('button') || $('r-patron')).focus();
    }
  } catch (e) {
    if (mi !== secuencia) return;
    foco = null;
    estadoError(estado, e, cargar);
  }
}

$('form-regla').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  limpiarErrores($('form-regla'));
  $('e-general').hidden = true;
  const patron = $('r-patron').value.trim();
  let ok = true;
  if (!patron) { errorCampo('r-patron', 'Escriba el texto a buscar.'); ok = false; }
  if (!$('r-cat').value) { errorCampo('r-cat', 'Elija una categoría.'); ok = false; }
  if (!ok) { $('form-regla').querySelector('[aria-invalid="true"]').focus(); return; }
  await bloqueando($('r-crear'), async () => {
    try {
      const r = await enviar('POST', '/reglas', {
        patron, tipo_patron: $('r-tipo').value, categoria_id: $('r-cat').value,
        prioridad: Number($('r-prio').value) || 0, aplicar_pendientes: $('r-aplicar').checked,
      });
      $('form-regla').reset();
      $('r-prio').value = '100';
      aviso(r.aplicadas ? `Regla creada. Clasificó ${plural(r.aplicadas, 'movimiento', 'movimientos')}.` : 'Regla creada.');
      foco = [r.id, 'alternar'];
      await cargar();
    } catch (e) {
      const campo = { regla_duplicada: 'r-patron', patron_invalido: 'r-patron', categoria_inactiva: 'r-cat' }[e.codigo];
      if (campo) { errorCampo(campo, mensajeError(e)); $(campo).focus(); } else {
        const g = $('e-general');
        g.textContent = mensajeError(e);
        g.hidden = false;
      }
    }
  });
});

async function alternar(r, boton) {
  await bloqueando(boton, async () => {
    try {
      await enviar('PATCH', `/reglas/${r.id}`, { activa: !r.activa });
      aviso(r.activa ? 'Regla desactivada.' : 'Regla activada.');
      foco = [r.id, 'alternar'];
      await cargar();
    } catch (e) {
      aviso(mensajeError(e), true);
    }
  });
}

const dlg = $('dlg-borrar');
function abrirBorrar(r, origen) {
  origenFoco = origen;
  borrando = r;
  $('borrar-texto').textContent = `¿Eliminar la regla «${r.patron}»?`;
  abrirDialogo(dlg);
  $('borrar-no').focus();
}
$('borrar-no').addEventListener('click', () => cerrarDialogo(dlg));
dlg.addEventListener('close', () => { if (!foco && origenFoco?.isConnected) origenFoco.focus(); });
$('borrar-ok').addEventListener('click', () => bloqueando($('borrar-ok'), async () => {
  try {
    await enviar('DELETE', `/reglas/${borrando.id}`);
    foco = [null, null];
    cerrarDialogo(dlg);
    aviso('Regla eliminada.');
    await cargar();
  } catch (e) {
    cerrarDialogo(dlg);
    aviso(mensajeError(e), true);
  }
}));

async function iniciar() {
  estadoCargando(estado);
  try {
    categorias = await todas('/categorias');
  } catch (e) {
    estadoError(estado, e, iniciar);
    return;
  }
  opciones($('r-cat'), categorias.filter((c) => c.activa), {
    vacio: 'Elija una categoría', texto: (c) => `${c.nombre} (${c.naturaleza === 'gasto' ? 'gasto' : 'ingreso'})`,
  });
  cargar();
}
iniciar();
