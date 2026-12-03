// Utilidades de interfaz. Todo texto de usuario entra con textContent: nunca HTML como texto.
import { mensajeError } from './api.js';

export function el(etiqueta, props = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'texto') nodo.textContent = v;
    else if (k === 'clase') nodo.className = v;
    else if (k.startsWith('on')) nodo.addEventListener(k.slice(2), v);
    else nodo.setAttribute(k, v === true ? '' : v);
  }
  for (const h of hijos.flat()) {
    if (h === null || h === undefined || h === false) continue;
    nodo.append(h instanceof Node ? h : document.createTextNode(String(h)));
  }
  return nodo;
}

export const $ = (id) => document.getElementById(id);
export function vaciar(nodo) { nodo.replaceChildren(); return nodo; }

// Éxito: breve y automático. Error: role="alert" y se queda hasta que se cierre.
export function aviso(texto, mal = false) {
  const caja = $('avisos');
  if (!mal) {
    const n = el('p', { clase: 'aviso', texto });
    caja.append(n);
    setTimeout(() => n.remove(), 6000);
    return;
  }
  const n = el('div', { clase: 'aviso mal', role: 'alert' }, el('span', { texto }), ' ',
    el('button', { type: 'button', clase: 'btn chico cerrar-aviso', texto: 'Cerrar', 'aria-label': 'Cerrar el aviso de error', onclick: () => n.remove() }));
  caja.append(n);
}

// Estados de una vista: cargando, vacío, error con salida.
export function estadoCargando(nodo, texto = 'Cargando…') {
  vaciar(nodo).append(el('p', { clase: 'cargando', texto }));
  nodo.className = 'estado';
  nodo.hidden = false;
}
export function estadoVacio(nodo, titulo, texto, ...acciones) {
  vaciar(nodo).append(el('h2', { texto: titulo }), el('p', { texto }),
    acciones.length ? el('div', { clase: 'acciones' }, acciones) : null);
  nodo.className = 'estado';
  nodo.hidden = false;
}
export function estadoError(nodo, error, reintentar) {
  vaciar(nodo).append(
    el('h2', { texto: 'No se pudo cargar' }),
    el('p', { texto: mensajeError(error), role: 'alert' }),
    reintentar ? el('button', { type: 'button', clase: 'btn primario', texto: 'Reintentar', onclick: reintentar }) : null,
  );
  nodo.className = 'estado error';
  nodo.hidden = false;
}
export function ocultarEstado(nodo) { nodo.hidden = true; vaciar(nodo); }

// Bloquea el botón mientras dura la acción (evita el doble envío).
export async function bloqueando(boton, accion) {
  if (boton.disabled) return undefined;
  const teniaFoco = document.activeElement === boton;
  boton.disabled = true;
  boton.setAttribute('aria-busy', 'true');
  try {
    return await accion();
  } finally {
    boton.disabled = false;
    boton.removeAttribute('aria-busy');
    if (teniaFoco && boton.isConnected) boton.focus(); // un botón deshabilitado pierde el foco
  }
}

export function errorCampo(idCampo, mensaje) {
  const campo = $(idCampo);
  const p = $(`e-${idCampo}`);
  if (!p) return;
  if (mensaje) {
    p.textContent = mensaje;
    p.setAttribute('role', 'alert');
    p.hidden = false;
    if (campo) {
      campo.setAttribute('aria-invalid', 'true');
      const ids = new Set((campo.getAttribute('aria-describedby') || '').split(' ').filter(Boolean));
      ids.add(p.id);
      campo.setAttribute('aria-describedby', [...ids].join(' '));
    }
  } else {
    p.textContent = '';
    p.hidden = true;
    if (campo) {
      campo.removeAttribute('aria-invalid');
      const ids = (campo.getAttribute('aria-describedby') || '').split(' ').filter((i) => i && i !== p.id);
      if (ids.length) campo.setAttribute('aria-describedby', ids.join(' '));
      else campo.removeAttribute('aria-describedby');
    }
  }
}
export function limpiarErrores(contenedor) {
  contenedor.querySelectorAll('.error-campo').forEach((p) => { p.hidden = true; p.textContent = ''; });
  contenedor.querySelectorAll('[aria-invalid]').forEach((c) => c.removeAttribute('aria-invalid'));
}

// Tabla accesible como alternativa a un gráfico o como listado.
// columnas: [{ titulo, num }]; filas: arreglos de cadenas.
export function tabla(titulo, columnas, filas) {
  return el('table', { clase: 'tabla' },
    el('caption', { clase: 'oculto', texto: titulo }),
    el('thead', {}, el('tr', {}, columnas.map((c) => el('th', { scope: 'col', clase: c.num ? 'num' : '', texto: c.titulo })))),
    el('tbody', {}, filas.map((f) => el('tr', {}, f.map((v, i) => el('td', { clase: columnas[i].num ? 'num' : '', texto: v }))))));
}

export function abrirDialogo(dlg) {
  if (!dlg.open) dlg.showModal();
}
export function cerrarDialogo(dlg) {
  if (dlg.open) dlg.close();
}

export function opciones(select, items, { vacio, valor = (i) => i.id, texto = (i) => i.nombre } = {}) {
  vaciar(select);
  if (vacio !== undefined) select.append(el('option', { value: '', texto: vacio }));
  for (const i of items) select.append(el('option', { value: valor(i), texto: texto(i) }));
}

// Tablas que en pantallas estrechas se apilan como tarjetas (CSS). Al cambiar `display`, algunos
// navegadores pierden la semántica de tabla: se declara con roles y cada celda lleva su etiqueta.
export function apilar(tabla) {
  const titulos = [...tabla.tHead.rows[0].cells].map((c) => c.textContent.trim());
  tabla.setAttribute('role', 'table');
  tabla.tHead.setAttribute('role', 'rowgroup');
  tabla.tHead.rows[0].setAttribute('role', 'row');
  for (const th of tabla.tHead.rows[0].cells) th.setAttribute('role', 'columnheader');
  for (const cuerpo of tabla.tBodies) {
    cuerpo.setAttribute('role', 'rowgroup');
    for (const fila of cuerpo.rows) {
      fila.setAttribute('role', 'row');
      [...fila.cells].forEach((c, i) => {
        c.setAttribute('role', 'cell');
        c.setAttribute('data-label', titulos[i] || '');
      });
    }
  }
}
