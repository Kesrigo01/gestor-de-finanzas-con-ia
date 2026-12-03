import { enviar, llamar, mensajeError, obtener, todas } from './api.js';
import { cop, fecha, plural } from './formato.js';
import { $, apilar, aviso, bloqueando, el, errorCampo, estadoCargando, estadoError, limpiarErrores, ocultarEstado, opciones, vaciar } from './ui.js';

const estado = $('estado');
const ESTADOS = { nueva: 'Nueva', duplicada: 'Duplicada', posible_duplicada: 'Posible duplicada', error: 'Con error' };
const ERRORES_FILA = {
  fecha_invalida: 'La fecha no coincide con el formato del perfil.',
  fecha_fuera_de_rango: 'La fecha debe estar entre 2000 y 2100.',
  importe_invalido: 'El importe no se pudo leer.',
  descripcion_vacia: 'La descripción está vacía.',
  descripcion_larga: 'La descripción supera 300 caracteres.',
  importe_cero: 'El importe es cero.',
};
const S = { perfilGuardado: null, errores: 0, archivo: null, inspeccion: null, perfil: null, importacion: null, cuentaId: null, cuentas: [], perfiles: [], pendientes: new Set() };

function paso(n) {
  for (const i of [1, 2, 3, 4]) $(`paso-${i}`).hidden = i !== n;
  document.querySelectorAll('#pasos li').forEach((li) => {
    if (Number(li.dataset.paso) === n) li.setAttribute('aria-current', 'step');
    else li.removeAttribute('aria-current');
  });
  const h = $(`h-${n}`);
  h.setAttribute('tabindex', '-1');
  h.focus();
}

// ---- paso 1
async function iniciar() {
  estadoCargando(estado);
  try {
    [S.cuentas, S.perfiles] = await Promise.all([todas('/cuentas'), todas('/perfiles-csv')]);
  } catch (e) {
    estadoError(estado, e, iniciar);
    return;
  }
  ocultarEstado(estado);
  const activas = S.cuentas.filter((c) => c.activa);
  if (!activas.length) {
    $('paso-1').hidden = true;
    estado.hidden = false;
    vaciar(estado).append(el('h2', { texto: 'Primero cree una cuenta' }), el('p', { texto: 'Los movimientos importados se guardan en una cuenta.' }), el('a', { clase: 'btn primario', href: '/cuentas', texto: 'Ir a cuentas' }));
    return;
  }
  opciones($('i-cuenta'), activas, { vacio: 'Elija una cuenta' });
  opciones($('i-perfil'), S.perfiles, { vacio: 'Crear un perfil nuevo con este archivo', texto: (p) => `${p.nombre} (versión ${p.version})` });
  paso(1);
}

function parametrosLectura() {
  return {
    codificacion: $('i-cod').value, delimitador: $('i-delim').value || ',', comillas: $('i-com').value || '"',
    filas_omitir: Number($('i-omitir').value) || 0, tiene_encabezado: $('i-enc').checked,
  };
}

async function inspeccionar() {
  const p = parametrosLectura();
  const form = new FormData();
  form.append('archivo', S.archivo);
  for (const [k, v] of Object.entries(p)) form.append(k, String(v));
  return llamar('POST', '/perfiles-csv/inspeccionar', { form });
}

$('form-archivo').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  limpiarErrores($('paso-1'));
  let ok = true;
  if (!$('i-cuenta').value) { errorCampo('i-cuenta', 'Elija la cuenta de destino.'); ok = false; }
  if (!$('i-archivo').files.length) { errorCampo('i-archivo', 'Elija un archivo CSV.'); ok = false; }
  if (!ok) { $('paso-1').querySelector('[aria-invalid="true"]').focus(); return; }
  S.archivo = $('i-archivo').files[0];
  S.cuentaId = $('i-cuenta').value;
  await bloqueando($('b-siguiente-1'), async () => {
    try {
      if ($('i-perfil').value) {
        S.perfil = S.perfiles.find((p) => p.id === $('i-perfil').value);
        await crearPrevia();
        return;
      }
      let r = await inspeccionar();
      const p = parametrosLectura();
      if ((r.sugerido.codificacion !== p.codificacion || r.sugerido.delimitador !== p.delimitador) && !S.sugerido) {
        // Se aplica lo detectado una sola vez; el usuario puede corregirlo y volver a continuar.
        S.sugerido = true;
        $('i-cod').value = r.sugerido.codificacion;
        $('i-delim').value = r.sugerido.delimitador;
        r = await inspeccionar();
        aviso('Se ajustaron la codificación y el delimitador según el archivo.');
      }
      S.inspeccion = r;
      prepararPerfil(r);
      paso(2);
    } catch (e) {
      errorCampo('i-archivo', mensajeError(e));
      $('i-archivo').focus();
    }
  });
});
$('i-archivo').addEventListener('change', () => { S.sugerido = false; });

// ---- paso 2
const SELECTS = ['p-fecha', 'p-desc', 'p-valor', 'p-deb', 'p-cre', 'p-imp2', 'p-ind'];
function prepararPerfil(r) {
  const conEnc = $('i-enc').checked;
  const cols = r.columnas.map((nombre, i) => ({ valor: conEnc ? nombre : String(i), texto: conEnc ? nombre : `Columna ${i + 1}` }));
  for (const id of SELECTS) opciones($(id), cols, { valor: (c) => c.valor, texto: (c) => c.texto });
  opciones($('p-ref'), cols, { vacio: 'Sin referencia', valor: (c) => c.valor, texto: (c) => c.texto });
  const t = el('table', { clase: 'tabla' }, el('caption', { clase: 'oculto', texto: 'Primeras filas del archivo' }),
    el('thead', {}, el('tr', {}, cols.map((c) => el('th', { scope: 'col', texto: c.texto })))),
    el('tbody', {}, r.filas.map((f) => el('tr', {}, cols.map((_, i) => el('td', { texto: f[i] ?? '' }))))));
  vaciar($('vista-previa')).append(t);
  limpiarErrores($('form-perfil'));
  $('e-p-general').hidden = true;
}

function mostrarModo() {
  for (const m of ['con_signo', 'debito_credito', 'importe_indicador']) $(`modo-${m}`).hidden = $('p-modo').value !== m;
}
$('p-modo').addEventListener('change', mostrarModo);
document.querySelectorAll('[data-volver]').forEach((b) => b.addEventListener('click', () => paso(Number(b.dataset.volver))));

function columna(id) {
  const v = $(id).value;
  if (v === '') return null;
  return $('i-enc').checked ? v : Number(v);
}

function construirConfig() {
  const modo = $('p-modo').value;
  const modos = {
    con_signo: { modo, columna: columna('p-valor'), invertir_signo: $('p-invertir').checked },
    debito_credito: { modo, columna_debito: columna('p-deb'), columna_credito: columna('p-cre') },
    importe_indicador: { modo, columna: columna('p-imp2'), columna_indicador: columna('p-ind'), valor_debito: $('p-vd').value, valor_credito: $('p-vc').value },
  };
  const columnas = { fecha: columna('p-fecha'), descripcion: columna('p-desc') };
  if (columna('p-ref') !== null) columnas.referencia = columna('p-ref');
  return {
    ...parametrosLectura(), columnas, formato_fecha: $('p-formato').value.trim(),
    separador_decimal: $('p-dec').value, separador_miles: $('p-mil').value || null,
    modo_importe: modos[modo], referencia_unica: $('p-unica').checked,
    patrones_transferencia: $('p-trans').value.split('\n').map((x) => x.trim()).filter(Boolean),
  };
}

$('form-perfil').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  limpiarErrores($('form-perfil'));
  const nombre = $('p-nombre').value.trim();
  if (!nombre) { errorCampo('p-nombre', 'Escriba un nombre para el perfil.'); $('p-nombre').focus(); return; }
  await bloqueando($('b-perfil'), async () => {
    try {
      const configuracion = construirConfig();
      const firma = JSON.stringify(configuracion);
      const previo = S.perfilGuardado;
      if (previo && previo.nombre === nombre && previo.firma === firma) {
        S.perfil = previo.perfil; // reintento tras un fallo posterior: se reutiliza el perfil ya creado
      } else if (previo && previo.nombre === nombre) {
        // cambió la configuración después de crearlo: nueva versión del mismo perfil
        guardarPerfil(await enviar('PUT', `/perfiles-csv/${previo.perfil.id}`, { configuracion }), nombre, firma);
      } else {
        guardarPerfil(await enviar('POST', '/perfiles-csv', { nombre, configuracion }), nombre, firma);
      }
    } catch (e) {
      if (e.codigo === 'nombre_duplicado') errorCampo('p-nombre', 'Ya existe un perfil con ese nombre.');
      else {
        const campos = (e.errores || []).map((x) => x.campo).join(', ');
        if (campos.includes('formato_fecha')) errorCampo('p-formato', 'Debe incluir día, mes y año explícitos. Ejemplo: %d/%m/%Y');
        const g = $('e-p-general');
        g.textContent = `${mensajeError(e)}${campos ? ` (${campos})` : ''}`;
        g.hidden = false;
      }
      return;
    }
    try {
      await crearPrevia();
    } catch (e) {
      const g = $('e-p-general');
      g.textContent = mensajeError(e);
      g.hidden = false;
    }
  });
});

function guardarPerfil(perfil, nombre, firma) {
  S.perfil = perfil;
  S.perfilGuardado = { perfil, nombre, firma };
  // la lista y el selector del paso 1 reflejan siempre la versión activa
  S.perfiles = [...S.perfiles.filter((p) => p.nombre !== perfil.nombre), perfil];
  opciones($('i-perfil'), S.perfiles, { vacio: 'Crear un perfil nuevo con este archivo', texto: (p) => `${p.nombre} (versión ${p.version})` });
}

// ---- paso 3
async function crearPrevia() {
  const form = new FormData();
  form.append('cuenta_id', S.cuentaId);
  form.append('perfil_id', S.perfil.id);
  form.append('archivo', S.archivo);
  S.importacion = await llamar('POST', '/importaciones', { form });
  await mostrarPrevia();
}

const celdaImporte = (f) => (f.importe === null ? '—' : cop(f.importe));
const celdaFecha = (f) => (f.fecha ? fecha(f.fecha) : '—');

async function mostrarPrevia() {
  const imp = S.importacion;
  S.pendientes = new Set();
  const [dud, err, todo] = await Promise.all([
    todas(`/importaciones/${imp.id}/filas`, { estado: 'posible_duplicada' }), // todas las páginas
    todas(`/importaciones/${imp.id}/filas`, { estado: 'error' }),
    obtener(`/importaciones/${imp.id}/filas`, { limite: 50 }),
  ]);
  vaciar($('conteos')).append(...[['Filas leídas', imp.total], ['Nuevas', imp.nuevas], ['Duplicadas', imp.duplicadas], ['Con error', imp.errores], ['Por decidir', imp.posibles_duplicadas ?? 0]]
    .map(([t, v]) => el('div', {}, el('dt', { texto: t }), el('dd', { texto: String(v) }))));
  $('dudosos').hidden = !dud.length;
  vaciar($('tabla-dudosos').tBodies[0]).append(...dud.map(filaDudosa));
  S.errores = err.length;
  $('con-errores').hidden = !err.length;
  $('aceptar-errores').checked = false;
  vaciar($('tabla-errores').tBodies[0]).append(...err.map((f) => el('tr', {}, el('td', { texto: String(f.numero) }), el('td', { texto: ERRORES_FILA[f.error_codigo] || `Fila no válida (${f.error_codigo})` }))));
  vaciar($('tabla-filas').tBodies[0]).append(...todo.items.map((f) => el('tr', {}, el('td', { texto: String(f.numero) }), el('td', { texto: celdaFecha(f) }), el('td', { clase: 'desc', texto: f.descripcion ?? '' }),
    el('td', { clase: 'num', texto: celdaImporte(f) }), el('td', {}, el('span', { clase: `etiqueta ${f.estado === 'error' ? 'mal' : f.estado === 'nueva' ? '' : 'aviso'}`, texto: ESTADOS[f.estado] || f.estado })))));
  ['tabla-dudosos', 'tabla-errores', 'tabla-filas'].forEach((id) => apilar($(id)));
  const mas = $('mas-filas');
  mas.hidden = !todo.siguiente;
  mas.textContent = todo.siguiente ? `Se muestran las primeras 50 de ${imp.total} filas.` : '';
  $('e-confirmar').hidden = true;
  actualizarConfirmar();
  ocultarEstado(estado);
  paso(3);
}

function filaDudosa(f) {
  S.pendientes.add(f.numero);
  const opcionesDecision = [el('option', { value: '', texto: 'Elija…' }), el('option', { value: 'importar', texto: 'Importar igualmente' }), el('option', { value: 'omitir', texto: 'Omitir' })];
  if (f.candidata) opcionesDecision.push(el('option', { value: 'vincular', texto: 'Vincular al movimiento existente' })); // anulado: no se ofrece
  const sel = el('select', { 'aria-label': `Decisión para la fila ${f.numero}` }, ...opcionesDecision);
  sel.addEventListener('change', async () => {
    if (!sel.value) return;
    sel.disabled = true;
    try {
      await enviar('PATCH', `/importaciones/${S.importacion.id}/filas/${f.numero}`, { accion: sel.value });
      S.pendientes.delete(f.numero);
    } catch (e) {
      sel.value = '';
      S.pendientes.add(f.numero);
      aviso(mensajeError(e), true);
    } finally {
      sel.disabled = false;
      actualizarConfirmar();
    }
  });
  return el('tr', {}, el('td', { texto: String(f.numero) }), el('td', { texto: celdaFecha(f) }), el('td', { clase: 'desc', texto: f.descripcion ?? '' }), el('td', { clase: 'num', texto: celdaImporte(f) }),
    el('td', { clase: 'desc', texto: f.candidata ? `${fecha(f.candidata.fecha)} · ${f.candidata.descripcion} · ${cop(f.candidata.importe)}` : 'El movimiento existente fue anulado: ya no se puede vincular.' }), el('td', {}, sel));
}

function actualizarConfirmar() {
  const g = $('e-confirmar');
  let motivo = '';
  if (S.pendientes.size) motivo = `Falta decidir ${plural(S.pendientes.size, 'posible duplicado', 'posibles duplicados')}.`;
  else if (S.errores > 0 && !$('aceptar-errores').checked) motivo = 'Marque que acepta omitir las filas con error para continuar.';
  $('confirmar').disabled = Boolean(motivo);
  g.textContent = motivo;
  g.hidden = !motivo;
}
$('aceptar-errores').addEventListener('change', actualizarConfirmar);

$('confirmar').addEventListener('click', () => bloqueando($('confirmar'), async () => {
  try {
    const r = await enviar('POST', `/importaciones/${S.importacion.id}/confirmar`, { aceptar_errores: $('aceptar-errores').checked });
    $('resultado').textContent = `Se ${r.nuevas === 1 ? 'importó' : 'importaron'} ${plural(r.nuevas, 'movimiento', 'movimientos')}. ${plural(r.duplicadas, 'fila no se importó', 'filas no se importaron')} porque ya existían o se omitieron.`;
    paso(4);
  } catch (e) {
    const g = $('e-confirmar');
    g.textContent = mensajeError(e);
    g.hidden = false;
  }
}));

$('descartar').addEventListener('click', () => bloqueando($('descartar'), async () => {
  try {
    await llamar('DELETE', `/importaciones/${S.importacion.id}`);
    aviso('La previa se descartó. No se guardó ningún movimiento.');
    reiniciar();
  } catch (e) {
    aviso(mensajeError(e), true);
  }
}));

function reiniciar() {
  $('form-archivo').reset();
  S.archivo = null; S.importacion = null; S.sugerido = false; S.perfilGuardado = null; S.errores = 0;
  limpiarErrores($('paso-1'));
  iniciar();
}
$('otra').addEventListener('click', reiniciar);
iniciar();
