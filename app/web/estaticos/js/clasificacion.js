import { enviar, mensajeError, obtener, todas } from './api.js';
import { fecha, plural } from './formato.js';
import {
  $, apilar, aviso, bloqueando, el, estadoCargando, estadoError, estadoVacio, ocultarEstado, vaciar,
} from './ui.js';

const MAX_PENDIENTES = 500;
const usd = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 4 });
const MOTIVOS = {
  ia_apagada: 'La IA está apagada (es lo normal). Todo funciona con reglas. Para usarla, ponga IA_HABILITADA=true y su clave en el archivo .env y reinicie la aplicación.',
  tope_cero: 'El tope mensual es 0: la IA está desactivada.',
  sin_precio: 'El modelo configurado no tiene precio registrado: la IA está desactivada.',
  sin_clave: 'Falta la clave del proveedor (ANTHROPIC_API_KEY en .env): la IA está desactivada.',
  sobrecosto: 'Una llamada costó más de lo reservado, así que la IA quedó bloqueada este mes. Revise el consumo en la consola del proveedor.',
  tope_agotado: 'Se agotó el tope mensual. Lo ambiguo queda sin categoría y puede usar reglas; no hay cola ni gasto automático al cambiar de mes.',
};
const RESULTADOS = {
  usada: 'La IA clasificó los textos enviados.',
  cache: 'Se usaron respuestas guardadas: no hubo envío ni costo.',
  deshabilitada: 'La IA no se usó: solo actuaron las reglas.',
  tope_agotado: 'Se alcanzó el tope mensual: lo que faltó quedó sin categoría.',
  no_disponible: 'La IA no respondió. Lo pendiente quedó sin categoría; puede reintentar más tarde.',
  respuesta_invalida: 'La IA devolvió una respuesta que no se pudo usar. Lo pendiente quedó sin categoría.',
};
const ESTADOS = { deshabilitada: 'Deshabilitada', activa: 'Activa', tope_agotado: 'Tope agotado', bloqueada: 'Bloqueada' };
const TIPOS = { gasto: 'Gasto', ingreso: 'Ingreso' };
let categorias = [];
let previaActual = null;
const nombre = (id) => categorias.find((c) => c.id === id)?.nombre ?? '(categoría desconocida)';
const pct = (cadena) => `${Math.round(Number(cadena) * 100)} %`; // solo para mostrar
const conteos = (pares) => pares.map(([t, v]) => el('div', {}, el('dt', { texto: t }), el('dd', { texto: String(v) })));

// ---- estado y consumo
let estadoIa = null;
async function cargarIa() {
  const caja = $('ia-estado');
  try {
    estadoIa = await obtener('/ia/consumo');
  } catch (e) {
    caja.className = '';
    vaciar(caja).append(el('p', { texto: mensajeError(e), role: 'alert' }), el('button', { type: 'button', clase: 'btn', texto: 'Reintentar', onclick: cargarIa }));
    return;
  }
  const d = estadoIa;
  caja.className = '';
  vaciar(caja).append(...[
    el('dl', { clase: 'conteos' }, ...conteos([
      ['Estado', ESTADOS[d.estado]], ['Tope del mes', usd.format(d.tope_usd)],
      ['Gastado', usd.format(d.gastado_usd)], ['Reservado en curso', usd.format(d.reservado_usd)],
      ['Disponible', usd.format(d.disponible_usd)],
    ])),
    el('p', {}, el('label', { for: 'ia-uso', texto: `Uso del tope: ${d.porcentaje_usado} %` }), ' ',
      el('progress', { id: 'ia-uso', max: '100', value: String(Math.min(100, d.porcentaje_usado)), clase: d.porcentaje_usado >= 100 ? 'excedido' : '', 'aria-valuetext': `${d.porcentaje_usado} % del tope` }, `${d.porcentaje_usado} %`)),
    d.aviso_80 && d.estado === 'activa' ? el('p', { clase: 'nota', role: 'status', texto: `Ya usó el ${d.porcentaje_usado} % del tope mensual de la IA.` }) : null,
    d.motivo ? el('p', { clase: 'nota', role: d.estado === 'bloqueada' ? 'alert' : 'status', texto: MOTIVOS[d.motivo] || d.motivo }) : null,
    el('p', { clase: 'ayuda', texto: `Modelo: ${d.modelo}. El tope es del mes calendario (hora de Bogotá) y solo cuenta lo que se gasta desde esta aplicación.` }),
  ].filter(Boolean));
}

// ---- sugerencias
async function cargarSugerencias() {
  const est = $('sug-estado');
  estadoCargando(est, 'Cargando sugerencias…');
  $('sug-lista').hidden = true;
  try {
    const items = await todas('/transacciones', { con_sugerencia: true });
    if (!items.length) {
      estadoVacio(est, 'No hay sugerencias', 'Las sugerencias aparecen cuando la IA no está segura de una categoría.');
      return;
    }
    ocultarEstado(est);
    $('sug-lista').hidden = false;
    vaciar($('sug-tabla').tBodies[0]).append(...items.map((t) => el('tr', {},
      el('td', { texto: fecha(t.fecha) }),
      el('td', { clase: 'desc', texto: t.descripcion }),
      el('td', {}, `${nombre(t.categoria_sugerida_id)} `, el('span', { clase: 'etiqueta aviso', texto: `Confianza ${pct(t.confianza_sugerida)}` })),
      el('td', {}, el('button', { type: 'button', clase: 'btn chico primario', texto: 'Aceptar', 'aria-label': `Aceptar la sugerencia ${nombre(t.categoria_sugerida_id)} para «${t.descripcion}»`, onclick: (ev) => aceptar(t, ev.currentTarget) })))));
    apilar($('sug-tabla'));
  } catch (e) {
    estadoError(est, e, cargarSugerencias);
  }
}
async function aceptar(t, boton) {
  await bloqueando(boton, async () => {
    try {
      await enviar('POST', `/transacciones/${t.id}/sugerencia/aceptar`, { recordar: true });
      aviso('Sugerencia aceptada. Se recordará para movimientos parecidos.');
      await cargarSugerencias();
      ($('sug-tabla').tBodies[0].querySelector('button') || $('preparar')).focus();
    } catch (e) {
      aviso(mensajeError(e), true);
    }
  });
}

// ---- clasificar pendientes
async function recolectar(reclasificar) {
  const ids = [];
  let truncado = false;
  let cursor = null;
  do {
    const p = await obtener('/transacciones', { limite: 200, cursor, sin_categoria: !reclasificar });
    for (const t of p.items) {
      if (t.tipo === 'transferencia' || t.origen_categoria === 'manual') continue;
      if (!reclasificar && t.categoria_id) continue;
      if (ids.length >= MAX_PENDIENTES) { truncado = true; return { ids, truncado }; }
      ids.push(t.id);
    }
    cursor = p.siguiente;
  } while (cursor);
  return { ids, truncado };
}

// La identidad de un texto es naturaleza + texto: el mismo texto puede salir como gasto y como ingreso.
const clave = (nat, texto) => JSON.stringify([nat, texto]);

function textosMarcados() {
  return [...$('cla-tabla').tBodies[0].querySelectorAll('input:checked')].map((i) => {
    const [naturaleza, texto] = JSON.parse(i.value);
    return { texto, naturaleza };
  });
}
function actualizarEnvio() {
  const n = textosMarcados().length;
  $('con-ia').disabled = n === 0;
  $('con-ia').textContent = n ? `Enviar ${plural(n, 'texto marcado', 'textos marcados')} y clasificar` : 'Marque al menos un texto para enviar';
}

$('preparar').addEventListener('click', () => bloqueando($('preparar'), async () => {
  const est = $('cla-estado');
  $('cla-previa').hidden = true;
  $('cla-resultado').hidden = true;
  estadoCargando(est, 'Revisando movimientos…');
  try {
    const reclasificar = $('reclasificar').checked;
    const { ids, truncado } = await recolectar(reclasificar);
    const aviso500 = $('cla-truncado');
    aviso500.hidden = !truncado;
    aviso500.textContent = truncado ? `Se revisan solo los primeros ${MAX_PENDIENTES} movimientos. Cuando termine, vuelva a preparar para seguir con el resto.` : '';
    if (!ids.length) {
      estadoVacio(est, 'No hay nada por clasificar', 'Todos los movimientos tienen categoría, o son transferencias.');
      return;
    }
    const p = await enviar('POST', '/clasificacion/previa', { ids, reclasificar });
    previaActual = { ids, reclasificar, items: p.items, categorias: p.categorias.map((c) => ({ nombre: c.nombre, naturaleza: c.naturaleza })) };
    ocultarEstado(est);
    vaciar($('cla-conteos')).append(...conteos([
      ['Movimientos revisados', ids.length], ['Los resuelven reglas o respuestas guardadas', p.resueltos_sin_ia],
      ['Textos que se enviarían', p.items.length], ['Sin envío posible', p.sin_envio],
    ]));
    const hayEnvio = p.ia_estado === null && p.items.length > 0;
    $('cla-envio').hidden = !hayEnvio;
    $('con-ia').hidden = !hayEnvio;
    vaciar($('cla-tabla').tBodies[0]).append(...p.items.map((i, n) => el('tr', {},
      el('td', {}, el('input', { type: 'checkbox', value: clave(i.naturaleza, i.texto), id: `env-${n}`, 'aria-label': `Enviar «${i.texto}» (${TIPOS[i.naturaleza].toLowerCase()})`, onchange: actualizarEnvio })),
      el('td', { clase: 'desc', texto: i.texto }),
      el('td', { texto: TIPOS[i.naturaleza] }),
      el('td', { clase: 'num', texto: String(i.movimientos) }))));
    apilar($('cla-tabla'));
    $('cla-categorias').textContent = p.categorias.map((c) => `${c.nombre} (${TIPOS[c.naturaleza].toLowerCase()})`).join(', ');
    $('cla-cat-omitidas').hidden = !p.categorias_omitidas;
    $('cla-cat-omitidas').textContent = p.categorias_omitidas ? `${plural(p.categorias_omitidas, 'categoría no se envía', 'categorías no se envían')} porque su nombre contiene una palabra oculta, un correo, una dirección web o un número largo.` : '';
    actualizarEnvio();
    const nota = $('cla-nota');
    nota?.remove();
    if (p.ia_estado) {
      $('cla-previa').append(el('p', { id: 'cla-nota', clase: 'nota', role: 'status', texto: p.ia_estado === 'deshabilitada' ? MOTIVOS[estadoIa?.motivo] || RESULTADOS.deshabilitada : MOTIVOS.tope_agotado }));
    } else if (!p.items.length) {
      $('cla-previa').append(el('p', { id: 'cla-nota', clase: 'ayuda', texto: 'No queda nada por enviar a la IA.' }));
    }
    $('cla-previa').hidden = false;
    $('cla-previa').scrollIntoView({ block: 'nearest' });
  } catch (e) {
    estadoError(est, e, () => $('preparar').click());
  }
}));

let ocupado = false; // «solo reglas» y «enviar» no pueden correr a la vez
async function ejecutar(boton, usarIa) {
  if (ocupado) return;
  ocupado = true;
  const otro = boton.id === 'con-ia' ? $('solo-reglas') : $('con-ia');
  const otroEstaba = otro.disabled;
  otro.disabled = true;
  await bloqueando(boton, async () => {
    try {
      const cuerpo = { ids: previaActual.ids, usar_ia: usarIa, reclasificar: previaActual.reclasificar };
      if (usarIa) {
        cuerpo.textos = textosMarcados();
        cuerpo.categorias = previaActual.categorias; // la lista completa que se mostró
      }
      const r = await enviar('POST', '/clasificacion/ejecutar', cuerpo);
      $('cla-previa').hidden = true;
      const caja = $('cla-resultado');
      caja.className = 'estado';
      vaciar(caja).append(...[
        el('h3', { texto: 'Resultado' }),
        el('dl', { clase: 'conteos' }, ...conteos([
          ['Revisados', r.procesados], ['Por reglas', r.por_regla], ['Por respuestas guardadas', r.por_cache],
          ['Por la IA', r.por_ia], ['Sugeridos', r.sugeridas], ['Sin categoría', r.sin_categoria],
          ['Textos omitidos', r.textos_omitidos],
        ])),
        el('p', { texto: RESULTADOS[r.ia_estado] || 'No hizo falta consultar a la IA.' }),
        r.textos_omitidos ? el('p', { texto: `${plural(r.textos_omitidos, 'texto no se envió', 'textos no se enviaron')} porque no estaban aprobados o dejaron de coincidir con lo que usted vio.` }) : null,
      ].filter(Boolean));
      caja.hidden = false;
      await Promise.all([cargarIa(), cargarSugerencias()]);
      caja.setAttribute('tabindex', '-1');
      caja.focus();
    } catch (e) {
      aviso(mensajeError(e), true);
    }
  });
  otro.disabled = otroEstaba;
  ocupado = false;
}
$('solo-reglas').addEventListener('click', (ev) => ejecutar(ev.currentTarget, false));
$('con-ia').addEventListener('click', (ev) => ejecutar(ev.currentTarget, true));
const marcar = (valor) => () => {
  $('cla-tabla').tBodies[0].querySelectorAll('input').forEach((i) => { i.checked = valor; });
  actualizarEnvio();
};
$('marcar-todos').addEventListener('click', marcar(true));
$('desmarcar-todos').addEventListener('click', marcar(false));

(async function iniciar() {
  try {
    categorias = await todas('/categorias');
  } catch (e) {
    estadoError($('sug-estado'), e, () => location.reload());
  }
  await Promise.all([cargarIa(), cargarSugerencias()]);
})();
