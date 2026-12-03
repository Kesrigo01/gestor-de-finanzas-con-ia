import { obtener } from './api.js';
import { cop, esCero, esNegativo, mesActual, mesLargo, mesValido, pct, sumarMeses } from './formato.js';
import { barrasCategorias, barrasPresupuesto, conVacio, lineasEvolucion, aNumero, gastoReal } from './graficos.js';
import { $, el, errorCampo, estadoCargando, estadoError, estadoVacio, ocultarEstado, tabla, vaciar } from './ui.js';

const estado = $('estado');
const contenido = $('contenido-dash');
const entrada = $('mes');
let mes = new URLSearchParams(location.search).get('mes');
if (!mesValido(mes)) mes = mesActual();
let secuencia = 0;

function textoComparacion(cmp, v, anteriorMes) {
  if (!cmp.anterior_tiene_datos) return `Sin movimientos en ${mesLargo(anteriorMes)}: no hay con qué comparar.`;
  const dif = v.diferencia;
  let dir = 'Igual que';
  if (esNegativo(dif)) dir = `${cop(dif.slice(1))} menos que`;
  else if (!esCero(dif)) dir = `${cop(dif)} más que`;
  if (v.porcentaje === null) return `${dir} en ${mesLargo(anteriorMes)}; porcentaje no calculable porque la base no es positiva.`;
  return `${dir} en ${mesLargo(anteriorMes)} (${pct(v.porcentaje)}).`;
}

function cifras(d) {
  const c = d.comparacion;
  const tarjetas = [
    ['Ingreso', d.ingreso, c.ingreso, ''],
    ['Gasto neto', d.gasto, c.gasto, ''],
    ['Balance (ingreso menos gasto)', d.balance, c.balance, 'balance'],
  ];
  vaciar($('cifras')).append(...tarjetas.map(([titulo, valor, v, clase]) => el('div', { clase: `cifra ${clase}` },
    el('h3', { texto: titulo }),
    el('p', { clase: 'valor', texto: d.tiene_datos ? cop(valor) : 'Sin datos' }),
    el('p', { clase: 'cmp', texto: d.tiene_datos ? textoComparacion(c, v, c.mes_anterior) : 'Este mes no tiene movimientos.' }))));
  const nota = $('nota-parcial');
  nota.hidden = !d.parcial;
  nota.textContent = d.parcial ? `Mes en curso: las cifras son parciales y se comparan con ${mesLargo(c.mes_anterior)} completo.` : '';
}

function categorias(d) {
  const hay = conVacio('g-categorias', d.categorias.length > 0, 'Sin gasto registrado este mes.');
  if (hay) barrasCategorias('g-categorias', d.categorias);
  vaciar($('t-categorias'));
  if (hay) {
    $('t-categorias').append(tabla('Gasto por categoría', [{ titulo: 'Categoría' }, { titulo: 'Gasto neto', num: true }, { titulo: 'Mes anterior', num: true }, { titulo: 'Variación', num: true }],
      d.categorias.map((x) => [x.nombre, cop(x.gasto), cop(x.anterior), `${cop(x.diferencia)}${x.porcentaje === null ? '' : ` (${pct(x.porcentaje)})`}`])));
  }
}

function presupuestos(d) {
  const caja = vaciar($('presupuestos'));
  const hay = d.presupuestos.length > 0;
  conVacio('g-presupuestos', hay, 'Aún no hay presupuestos para este mes.');
  vaciar($('t-presupuestos'));
  if (!hay) {
    caja.append(el('p', {}, 'Sin presupuestos para este mes. ', el('a', { href: '/presupuestos', texto: 'Definir presupuestos' }), '.'));
    return;
  }
  caja.append(el('ul', { clase: 'presup' }, d.presupuestos.map((p) => el('li', {},
    el('div', { clase: 'linea' }, el('strong', { texto: p.nombre }),
      el('span', {}, `${cop(p.gastado)} de ${cop(p.presupuesto)}`,
        p.porcentaje_usado === null ? ' · sin tope' : ` · ${pct(p.porcentaje_usado)}`),
      p.excedido ? el('span', { clase: 'etiqueta mal', texto: 'Superado' }) : el('span', { clase: 'etiqueta', texto: `Restan ${cop(p.restante)}` })),
    el('progress', { clase: p.excedido ? 'excedido' : '', max: Math.max(aNumero(p.presupuesto), 1), value: Math.min(aNumero(p.gastado), Math.max(aNumero(p.presupuesto), 1)), 'aria-label': `Uso del presupuesto de ${p.nombre}` })))));
  barrasPresupuesto('g-presupuestos', d.presupuestos);
  $('t-presupuestos').append(tabla('Presupuesto por categoría', [{ titulo: 'Categoría' }, { titulo: 'Presupuesto', num: true }, { titulo: 'Gastado', num: true }, { titulo: 'Restante', num: true }, { titulo: 'Estado' }],
    d.presupuestos.map((p) => [p.nombre, cop(p.presupuesto), cop(p.gastado), cop(p.restante), p.excedido ? 'Superado' : 'Dentro del presupuesto'])));
}

function evolucion(e) {
  const hay = conVacio('g-evolucion', e.meses.some((m) => m.tiene_datos), 'Aún no hay movimientos en estos meses.');
  vaciar($('t-evolucion'));
  if (!hay) return;
  lineasEvolucion('g-evolucion', e.meses);
  $('t-evolucion').append(tabla('Evolución mensual', [{ titulo: 'Mes' }, { titulo: 'Ingreso', num: true }, { titulo: 'Gasto neto', num: true }, { titulo: 'Balance', num: true }],
    e.meses.map((m) => [mesLargo(m.mes), m.tiene_datos ? cop(m.ingreso) : 'Sin datos', m.tiene_datos ? cop(m.gasto) : 'Sin datos', m.tiene_datos ? cop(m.balance) : 'Sin datos'])));
}

function realPrevisto(r) {
  const hay = conVacio('g-rvp', r.meses.some((m) => m.tiene_datos), 'Aún no hay gasto en estos meses.');
  vaciar($('t-rvp-tabla'));
  if (!hay) return;
  gastoReal('g-rvp', r.meses);
  $('t-rvp-tabla').append(tabla('Gasto real; previsto aún no disponible', [{ titulo: 'Mes' }, { titulo: 'Gasto real', num: true }, { titulo: 'Previsto' }],
    r.meses.map((m) => [mesLargo(m.mes), m.tiene_datos ? cop(m.real) : 'Sin datos', 'Aún no disponible'])));
}

async function cargar() {
  const mi = ++secuencia;
  entrada.value = mes;
  errorCampo('mes', '');
  history.replaceState(null, '', `?mes=${mes}`);
  contenido.hidden = true;
  estadoCargando(estado, `Cargando ${mesLargo(mes)}…`);
  try {
    const desde = mesValido(sumarMeses(mes, -11)) ? sumarMeses(mes, -11) : '2000-01';
    const [d, e, r] = await Promise.all([
      obtener('/dashboard', { mes }),
      obtener('/graficos/evolucion', { desde, hasta: mes }),
      obtener('/graficos/real-vs-previsto', { desde, hasta: mes }),
    ]);
    if (mi !== secuencia) return;
    contenido.hidden = false;
    cifras(d); categorias(d); presupuestos(d); evolucion(e); realPrevisto(r);
    $('anuncio').textContent = `Mostrando ${mesLargo(mes)}.`;
    if (d.tiene_datos) ocultarEstado(estado);
    else {
      estadoVacio(estado, `Sin movimientos en ${mesLargo(mes)}`, 'Importe un archivo CSV o agregue un movimiento a mano para ver las cifras de este mes.',
        el('a', { clase: 'btn primario', href: '/importar', texto: 'Importar movimientos' }),
        el('a', { clase: 'btn', href: '/movimientos', texto: 'Agregar movimiento' }));
    }
  } catch (err) {
    if (mi !== secuencia) return;
    contenido.hidden = true;
    estadoError(estado, err, cargar);
  }
}

entrada.addEventListener('change', () => {
  if (!mesValido(entrada.value)) {
    errorCampo('mes', 'Escriba el mes con formato AAAA-MM y un año entre 2000 y 2100. Ejemplo: 2026-03.');
    return;
  }
  mes = entrada.value;
  cargar();
});
$('mes-ant').addEventListener('click', () => { if (mesValido(sumarMeses(mes, -1))) { mes = sumarMeses(mes, -1); cargar(); } });
$('mes-sig').addEventListener('click', () => { if (mesValido(sumarMeses(mes, 1))) { mes = sumarMeses(mes, 1); cargar(); } });
cargar();
