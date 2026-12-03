import { ErrorApi, enviar, mensajeError, obtener, todas } from './api.js';
import { IMPORTE_RE, cop, fecha, esNegativo } from './formato.js';
import {
  $, abrirDialogo, apilar, aviso, bloqueando, cerrarDialogo, el, errorCampo, estadoCargando, estadoError,
  estadoVacio, limpiarErrores, ocultarEstado, opciones, vaciar,
} from './ui.js';

const LIMITE = 25;
const estado = $('estado');
const lista = $('lista');
const cuerpo = $('tabla').tBodies[0];
let cuentas = [];
let categorias = [];
let cursores = [null];
let pagina = 0;
let siguiente = null;
let filtros = {};
let editando = null;
let anulando = null;
let origenFoco = null;
let secuencia = 0;
let focoDestino = null; // tras recargar la tabla, a dónde devolver el foco

const nombreCuenta = (id) => cuentas.find((c) => c.id === id)?.nombre ?? '(cuenta desconocida)';
const TIPOS = { gasto: 'Gasto', ingreso: 'Ingreso', transferencia: 'Transferencia' };

function leerFiltros() {
  const f = {};
  for (const [campo, id] of [['desde', 'f-desde'], ['hasta', 'f-hasta'], ['cuenta_id', 'f-cuenta'], ['categoria_id', 'f-categoria'], ['tipo', 'f-tipo'], ['texto', 'f-texto']]) {
    const v = $(id).value.trim();
    if (v) f[campo] = v;
  }
  if ($('f-sin').checked) f.sin_categoria = true;
  return f;
}

const ORIGENES = { manual: 'Manual', regla: 'Regla', ia: 'IA' };
const pct = (cadena) => `${Math.round(Number(cadena) * 100)} %`; // solo para mostrar

function selectorCategoria(t, td) {
  const sel = el('select', { 'aria-label': `Categoría de «${t.descripcion}»`, 'data-cat': t.id });
  if (t.tipo === 'transferencia') {
    sel.append(el('option', { value: '', texto: 'No aplica' }));
    sel.disabled = true;
    return sel;
  }
  sel.append(el('option', { value: '', texto: 'Sin categoría' }));
  for (const c of categorias.filter((x) => x.naturaleza === t.tipo && (x.activa || x.id === t.categoria_id))) {
    sel.append(el('option', { value: c.id, texto: c.nombre }));
  }
  sel.value = t.categoria_id || '';
  sel.addEventListener('change', async () => {
    const anterior = t.categoria_id || '';
    const recordar = $('recordar').checked;
    sel.disabled = true;
    try {
      const r = await enviar('PATCH', `/transacciones/${t.id}`, { categoria_id: sel.value || null, recordar });
      Object.assign(t, r);
      const aviso_ok = recordar && r.categoria_id ? 'Categoría actualizada. Se recordará para movimientos parecidos.' : 'Categoría actualizada.';
      if (recordar && r.categoria_id) { // la regla pudo clasificar otros movimientos de la página
        focoDestino = () => cuerpo.querySelector(`[data-cat="${t.id}"]`)?.focus();
        await cargar();
        aviso(aviso_ok); // con la tabla ya recargada: no queda ninguna petición en vuelo
        return;
      }
      aviso(aviso_ok);
      const nueva = celdaCategoria(t);
      td.replaceWith(nueva);
      nueva.querySelector('select').focus();
    } catch (e) {
      sel.value = anterior;
      aviso(mensajeError(e), true);
      sel.disabled = false;
      sel.focus(); // un select deshabilitado pierde el foco
    }
  });
  return sel;
}

// Categoría editable, con su origen y confianza (o la sugerencia pendiente de aceptar).
function celdaCategoria(t) {
  const td = el('td', {});
  const pie = [];
  if (t.categoria_id && ORIGENES[t.origen_categoria]) {
    pie.push(el('span', { clase: 'etiqueta suave', texto: t.origen_categoria === 'manual' ? 'Manual' : `${ORIGENES[t.origen_categoria]} · confianza ${pct(t.confianza)}` }));
  } else if (!t.categoria_id && t.categoria_sugerida_id) {
    const nombre = categorias.find((c) => c.id === t.categoria_sugerida_id)?.nombre ?? '(categoría desconocida)';
    pie.push(el('span', { clase: 'etiqueta aviso', texto: `Sugerida: ${nombre} · confianza ${pct(t.confianza_sugerida)}` }),
      el('button', { type: 'button', clase: 'btn chico', texto: 'Aceptar sugerencia', 'aria-label': `Aceptar la sugerencia ${nombre} para «${t.descripcion}»`, onclick: (ev) => aceptarSugerencia(t, ev.currentTarget) }));
  }
  td.append(el('div', { clase: 'cat-celda' }, selectorCategoria(t, td), pie.length ? el('div', { clase: 'acciones' }, pie) : null));
  return td;
}

async function aceptarSugerencia(t, boton) {
  await bloqueando(boton, async () => {
    try {
      await enviar('POST', `/transacciones/${t.id}/sugerencia/aceptar`, { recordar: $('recordar').checked });
      focoDestino = () => cuerpo.querySelector(`[data-cat="${t.id}"]`)?.focus();
      await cargar();
      aviso('Sugerencia aceptada.');
    } catch (e) {
      aviso(mensajeError(e), true);
    }
  });
}

function fila(t) {
  const anulada = Boolean(t.anulada_en);
  return el('tr', { clase: anulada ? 'anulada' : '' },
    el('td', { texto: fecha(t.fecha) }),
    el('td', { clase: 'desc' }, t.descripcion, ' ', el('span', { clase: 'etiqueta', texto: TIPOS[t.tipo] })),
    el('td', { texto: nombreCuenta(t.cuenta_id) }),
    celdaCategoria(t),
    el('td', { clase: 'num', texto: `${cop(t.importe)}${esNegativo(t.importe) ? ' (sale)' : ' (entra)'}` }),
    el('td', {}, el('div', { clase: 'acciones' },
      el('button', { type: 'button', clase: 'btn chico', 'data-id': t.id, 'data-accion': 'editar', 'aria-label': `Editar «${t.descripcion}»`, texto: 'Editar', onclick: (ev) => abrirEdicion(t, ev.currentTarget) }),
      el('button', { type: 'button', clase: 'btn chico peligro', 'data-id': t.id, 'data-accion': 'anular', 'aria-label': `Anular «${t.descripcion}»`, texto: 'Anular', onclick: (ev) => abrirAnular(t, ev.currentTarget) }))));
}

function enfocar(id) {
  const boton = id ? cuerpo.querySelector(`[data-id="${id}"][data-accion="editar"]`) : cuerpo.querySelector('[data-accion="editar"]');
  (boton || $('nuevo')).focus();
}
function aplicarFoco() {
  const f = focoDestino;
  focoDestino = null;
  if (f) f();
}

async function cargar() {
  const mi = ++secuencia; // una respuesta antigua nunca pisa a la más reciente
  estadoCargando(estado, 'Cargando movimientos…');
  lista.hidden = true;
  try {
    const p = await obtener('/transacciones', { ...filtros, limite: LIMITE, cursor: cursores[pagina] });
    if (mi !== secuencia) return;
    if (!p.items.length && pagina > 0) { // la página quedó vacía (p. ej. tras anular su único movimiento)
      pagina -= 1;
      cursores = cursores.slice(0, pagina + 1);
      return cargar();
    }
    siguiente = p.siguiente;
    if (!p.items.length) {
      const hay = Object.keys(filtros).length > 0;
      estadoVacio(estado, hay ? 'Ningún movimiento coincide' : 'Todavía no hay movimientos',
        hay ? 'Pruebe con otros filtros.' : 'Agregue un movimiento a mano o importe un archivo CSV de su banco.',
        hay ? null : el('a', { clase: 'btn primario', href: '/importar', texto: 'Importar CSV' }));
      aplicarFoco();
      return;
    }
    ocultarEstado(estado);
    lista.hidden = false;
    vaciar(cuerpo).append(...p.items.map(fila));
    apilar($('tabla'));
    $('anterior').disabled = pagina === 0;
    $('siguiente').disabled = !siguiente;
    $('pagina-n').textContent = `Página ${pagina + 1}`;
    aplicarFoco();
  } catch (e) {
    if (mi !== secuencia) return;
    focoDestino = null;
    estadoError(estado, e, cargar);
  }
}

function reiniciar() { cursores = [null]; pagina = 0; cargar(); }

// ---- alta y edición
const dlg = $('dlg-mov');
const CAMPOS = ['m-cuenta', 'm-fecha', 'm-importe', 'm-desc', 'm-cat'];

function categoriasPara(tipo, incluir) {
  return categorias.filter((c) => (c.activa || c.id === incluir) && (!tipo || c.naturaleza === tipo));
}
function refrescarCategoriasForm(seleccion = '') {
  let tipo = $('m-tipo').value;
  if (!tipo && IMPORTE_RE.test($('m-importe').value.trim())) tipo = $('m-importe').value.trim().startsWith('-') ? 'gasto' : 'ingreso';
  const items = tipo === 'transferencia' ? [] : categoriasPara(tipo, seleccion);
  opciones($('m-cat'), items, { vacio: 'Sin categoría' });
  $('m-cat').value = items.some((c) => c.id === seleccion) ? seleccion : '';
  $('m-cat').disabled = tipo === 'transferencia';
}

function abrirAlta(origen) {
  origenFoco = origen;
  editando = null;
  $('dlg-mov-t').textContent = 'Agregar movimiento';
  $('form-mov').reset();
  limpiarErrores(dlg);
  $('e-m-general').hidden = true;
  opciones($('m-cuenta'), cuentas.filter((c) => c.activa), { vacio: 'Elija una cuenta' });
  $('m-cuenta').disabled = false;
  refrescarCategoriasForm();
  abrirDialogo(dlg);
  $('m-cuenta').focus();
}
function abrirEdicion(t, origen) {
  origenFoco = origen;
  editando = t;
  $('dlg-mov-t').textContent = 'Editar movimiento';
  limpiarErrores(dlg);
  $('e-m-general').hidden = true;
  opciones($('m-cuenta'), cuentas, {});
  $('m-cuenta').value = t.cuenta_id;
  $('m-cuenta').disabled = true;
  $('m-fecha').value = t.fecha;
  $('m-importe').value = t.importe;
  $('m-desc').value = t.descripcion;
  $('m-tipo').value = t.tipo;
  refrescarCategoriasForm(t.categoria_id || '');
  abrirDialogo(dlg);
  $('m-fecha').focus();
}

function validar() {
  limpiarErrores(dlg);
  let ok = true;
  const falla = (id, msg) => { errorCampo(id, msg); ok = false; };
  if (!editando && !$('m-cuenta').value) falla('m-cuenta', 'Elija una cuenta.');
  const f = $('m-fecha').value;
  if (!f) falla('m-fecha', 'Indique la fecha.');
  else if (f < '2000-01-01' || f > '2100-12-31') falla('m-fecha', 'La fecha debe estar entre 2000 y 2100.');
  const imp = $('m-importe').value.trim();
  if (!imp) falla('m-importe', 'Indique el importe.');
  else if (!IMPORTE_RE.test(imp)) falla('m-importe', 'Use solo números, punto decimal y signo menos. Ejemplo: -45000.50');
  else if (/^-?0+(\.0+)?$/.test(imp)) falla('m-importe', 'El importe no puede ser cero.');
  if (!$('m-desc').value.trim()) falla('m-desc', 'Escriba una descripción.');
  if (!ok) dlg.querySelector('[aria-invalid="true"]')?.focus();
  return ok;
}

$('form-mov').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  if (!validar()) return;
  await bloqueando($('m-guardar'), async () => {
    try {
      const imp = $('m-importe').value.trim();
      const tipo = $('m-tipo').value || null;
      if (editando) {
        const cambios = { fecha: $('m-fecha').value, importe: imp, descripcion: $('m-desc').value.trim() };
        if (tipo && tipo !== editando.tipo) cambios.tipo = tipo;
        const cat = $('m-cat').value || null;
        if (cat !== (editando.categoria_id || null) || cambios.tipo) cambios.categoria_id = cat;
        await enviar('PATCH', `/transacciones/${editando.id}`, cambios);
      } else {
        await enviar('POST', '/transacciones', {
          cuenta_id: $('m-cuenta').value, fecha: $('m-fecha').value, importe: imp,
          descripcion: $('m-desc').value.trim(), tipo, categoria_id: $('m-cat').value || null,
        });
      }
      const idEditado = editando?.id;
      focoDestino = () => (idEditado ? enfocar(idEditado) : $('nuevo').focus());
      cerrarDialogo(dlg);
      aviso(editando ? 'Movimiento actualizado.' : 'Movimiento agregado.');
      reiniciar();
    } catch (e) {
      const campo = { categoria_no_aplica: 'm-cat', categoria_inactiva: 'm-cat', importe_cero: 'm-importe', cuenta_inactiva: 'm-cuenta' }[e.codigo];
      if (campo) errorCampo(campo, mensajeError(e));
      else {
        const g = $('e-m-general');
        g.textContent = mensajeError(e);
        g.hidden = false;
      }
    }
  });
});
$('m-cancelar').addEventListener('click', () => cerrarDialogo(dlg));
$('m-tipo').addEventListener('change', () => refrescarCategoriasForm($('m-cat').value));
$('m-importe').addEventListener('input', () => { if (!$('m-tipo').value) refrescarCategoriasForm($('m-cat').value); });
dlg.addEventListener('close', () => { if (!focoDestino) origenFoco?.focus(); });

// ---- anular
const dlgAnular = $('dlg-anular');
function abrirAnular(t, origen) {
  origenFoco = origen;
  anulando = t;
  $('anular-texto').textContent = `¿Anular «${t.descripcion}» por ${cop(t.importe)}?`;
  abrirDialogo(dlgAnular);
  $('anular-no').focus();
}
$('anular-no').addEventListener('click', () => cerrarDialogo(dlgAnular));
dlgAnular.addEventListener('close', () => { if (!focoDestino && origenFoco?.isConnected) origenFoco.focus(); });
$('anular-ok').addEventListener('click', () => bloqueando($('anular-ok'), async () => {
  try {
    await enviar('DELETE', `/transacciones/${anulando.id}`);
    focoDestino = () => enfocar(null);
    cerrarDialogo(dlgAnular);
    aviso('Movimiento anulado.');
    cargar();
  } catch (e) {
    cerrarDialogo(dlgAnular);
    aviso(mensajeError(e), true);
  }
}));

// ---- filtros y paginación
$('filtros').addEventListener('submit', (ev) => { ev.preventDefault(); filtros = leerFiltros(); reiniciar(); });
$('filtros').addEventListener('reset', () => setTimeout(() => { filtros = {}; reiniciar(); }, 0));
$('anterior').addEventListener('click', () => { if (pagina > 0) { pagina -= 1; cargar(); } });
$('siguiente').addEventListener('click', () => {
  if (!siguiente) return;
  cursores = cursores.slice(0, pagina + 1);
  cursores.push(siguiente);
  pagina += 1;
  cargar();
});
$('nuevo').addEventListener('click', (ev) => abrirAlta(ev.currentTarget));

async function iniciar() {
  estadoCargando(estado);
  try {
    [cuentas, categorias] = await Promise.all([todas('/cuentas'), todas('/categorias')]);
  } catch (e) {
    estadoError(estado, e instanceof ErrorApi ? e : new ErrorApi(0, 'red', ''), iniciar);
    return;
  }
  opciones($('f-cuenta'), cuentas, { vacio: 'Todas' });
  opciones($('f-categoria'), categorias, { vacio: 'Todas' });
  cargar();
}
iniciar();
