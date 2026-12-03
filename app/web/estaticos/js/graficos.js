// Dibujo con Chart.js servido localmente. Los importes llegan como cadenas ya calculadas por SQL;
// aquí solo se convierten a número para dibujar, y los textos usan la cadena original.
import { cop, mesCorto } from './formato.js';

const COLORES = { acento: '#0d6654', gasto: '#a12020', ingreso: '#0d6654', balance: '#1a4f9c', presupuesto: '#7a4b00', gris: '#4f5a54' };
const instancias = new Map();
const reducido = matchMedia('(prefers-reduced-motion: reduce)').matches;

// Trama de rayas: distingue una serie sin depender del color.
function trama(color) {
  const c = document.createElement('canvas');
  c.width = 10; c.height = 10;
  const g = c.getContext('2d');
  g.fillStyle = '#ffffff'; g.fillRect(0, 0, 10, 10);
  g.strokeStyle = color; g.lineWidth = 3;
  g.beginPath(); g.moveTo(-2, 12); g.lineTo(12, -2); g.moveTo(-2, 2); g.lineTo(2, -2); g.moveTo(8, 12); g.lineTo(12, 8); g.stroke();
  return g.createPattern(c, 'repeat');
}

export const aNumero = (s) => (s === null || s === undefined ? null : Number(s));

function base() {
  const C = window.Chart;
  C.defaults.font.family = 'system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
  C.defaults.font.size = 13;
  C.defaults.color = '#1b2420';
  return C;
}

export function dibujar(idCanvas, config) {
  const C = base();
  instancias.get(idCanvas)?.destroy();
  const canvas = document.getElementById(idCanvas);
  const opciones = config.options || {};
  config.options = { responsive: true, maintainAspectRatio: false, animation: reducido ? false : undefined, ...opciones };
  instancias.set(idCanvas, new C(canvas, config));
}

// Muestra el gráfico o, si no hay nada que dibujar, un texto explicativo.
export function conVacio(idCanvas, hayDatos, textoVacio) {
  const caja = document.getElementById(idCanvas).parentElement;
  let p = caja.nextElementSibling;
  if (!p?.classList.contains('vacio-grafico')) {
    p = document.createElement('p');
    p.className = 'vacio-pendiente vacio-grafico';
    caja.after(p);
  }
  p.textContent = textoVacio;
  p.hidden = hayDatos;
  caja.hidden = !hayDatos;
  if (!hayDatos) { instancias.get(idCanvas)?.destroy(); instancias.delete(idCanvas); }
  return hayDatos;
}

// Solo rotula ejes (dibujo): los valores exactos se muestran con la cadena original.
const ejeCop = { ticks: { callback: (v) => cop(`${Math.round(v)}.00`) } };

export function barrasCategorias(id, categorias) {
  const caja = document.getElementById(id).parentElement;
  caja.style.height = `${Math.max(288, categorias.length * 36 + 64)}px`;
  dibujar(id, {
    type: 'bar',
    data: {
      labels: categorias.map((c) => c.nombre),
      datasets: [{ label: 'Gasto neto del mes', data: categorias.map((c) => aNumero(c.gasto)), backgroundColor: COLORES.acento }],
    },
    options: {
      indexAxis: 'y',
      scales: { x: ejeCop },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${cop(categorias[ctx.dataIndex].gasto)}` } },
      },
    },
  });
}

export function barrasPresupuesto(id, lineas) {
  const caja = document.getElementById(id).parentElement;
  caja.style.height = `${Math.max(288, lineas.length * 56 + 80)}px`;
  dibujar(id, {
    type: 'bar',
    data: {
      labels: lineas.map((l) => l.nombre),
      datasets: [
        { label: 'Presupuesto (rayas)', data: lineas.map((l) => aNumero(l.presupuesto)), backgroundColor: trama(COLORES.presupuesto), borderColor: COLORES.presupuesto, borderWidth: 2 },
        { label: 'Gastado (liso)', data: lineas.map((l) => aNumero(l.gastado)), backgroundColor: COLORES.acento, borderColor: '#000000', borderWidth: 0 },
      ],
    },
    options: {
      indexAxis: 'y',
      scales: { x: ejeCop },
      plugins: {
        tooltip: {
          callbacks: {
            label: (ctx) => `${ctx.dataset.label}: ${cop(ctx.datasetIndex === 0 ? lineas[ctx.dataIndex].presupuesto : lineas[ctx.dataIndex].gastado)}`,
          },
        },
      },
    },
  });
}

export function lineasEvolucion(id, meses) {
  const serie = (campo, etiqueta, color, trazo, punto) => ({
    label: etiqueta, data: meses.map((m) => aNumero(m[campo])), borderColor: color, backgroundColor: color,
    borderDash: trazo, pointStyle: punto, spanGaps: false, tension: 0, pointRadius: 6, pointHoverRadius: 8, borderWidth: 2,
  });
  dibujar(id, {
    type: 'line',
    data: {
      labels: meses.map((m) => mesCorto(m.mes)),
      datasets: [
        serie('ingreso', 'Ingreso (línea continua, círculo)', COLORES.ingreso, [], 'circle'),
        serie('gasto', 'Gasto neto (guiones, cuadrado)', COLORES.gasto, [8, 4], 'rect'),
        serie('balance', 'Balance (puntos, triángulo)', COLORES.balance, [2, 4], 'triangle'),
      ],
    },
    options: {
      scales: { y: ejeCop },
      plugins: {
        legend: { labels: { usePointStyle: true } },
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const campo = ['ingreso', 'gasto', 'balance'][ctx.datasetIndex];
              return `${ctx.dataset.label.split(' (')[0]}: ${cop(meses[ctx.dataIndex][campo])}`;
            },
          },
        },
      },
    },
  });
}

// Solo gasto real: el previsto aún no existe (t6) y el presupuesto se compara por categoría.
export function gastoReal(id, meses) {
  dibujar(id, {
    type: 'bar',
    data: {
      labels: meses.map((m) => mesCorto(m.mes)),
      datasets: [{ label: 'Gasto real', data: meses.map((m) => aNumero(m.real)), backgroundColor: COLORES.acento }],
    },
    options: {
      scales: { y: ejeCop },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (ctx) => `Gasto real: ${cop(meses[ctx.dataIndex].real)}` } },
      },
    },
  });
}
