// Listado con alta, renombrado y activación para cuentas y categorías.
import { enviar, mensajeError, todas } from './api.js';
import { $, abrirDialogo, aviso, bloqueando, cerrarDialogo, el, errorCampo, estadoCargando, estadoError, estadoVacio, limpiarErrores, ocultarEstado, vaciar } from './ui.js';

export function iniciarCrud({ ruta, singular, vacio, celdas, cuerpoAlta }) {
  const estado = $('estado');
  const lista = $('lista');
  const cuerpo = $('tabla').tBodies[0];
  const dlg = $('dlg-editar');
  let editando = null;
  let origen = null;
  let secuencia = 0;
  let foco = null; // [id, accion] a enfocar tras recargar

  function aplicarFoco() {
    if (!foco) return;
    const [id, accion] = foco;
    foco = null;
    (cuerpo.querySelector(`[data-id="${id}"][data-accion="${accion}"]`) || $('c-nombre')).focus();
  }

  async function cargar() {
    const mi = ++secuencia; // descarta respuestas antiguas
    estadoCargando(estado);
    lista.hidden = true;
    try {
      const items = await todas(ruta);
      if (mi !== secuencia) return;
      if (!items.length) {
        estadoVacio(estado, vacio.titulo, vacio.texto);
        return;
      }
      ocultarEstado(estado);
      lista.hidden = false;
      vaciar(cuerpo).append(...items.map((i) => el('tr', {},
        celdas(i).map((t, n) => (n === 0 ? el('th', { scope: 'row', texto: t }) : el('td', { texto: t }))),
        el('td', {}, el('div', { clase: 'acciones' },
          el('button', { type: 'button', clase: 'btn chico', texto: 'Renombrar', 'data-id': i.id, 'data-accion': 'renombrar', 'aria-label': `Renombrar ${singular} «${i.nombre}»`, onclick: (ev) => abrir(i, ev.currentTarget) }),
          el('button', { type: 'button', clase: 'btn chico', texto: i.activa ? 'Desactivar' : 'Activar', 'data-id': i.id, 'data-accion': 'alternar', 'aria-label': `${i.activa ? 'Desactivar' : 'Activar'} ${singular} «${i.nombre}»`, onclick: (ev) => alternar(i, ev.currentTarget) }))))));
      aplicarFoco();
    } catch (e) {
      if (mi !== secuencia) return;
      foco = null;
      estadoError(estado, e, cargar);
    }
  }

  async function alternar(i, boton) {
    await bloqueando(boton, async () => {
      try {
        await enviar('PATCH', `${ruta}/${i.id}`, { activa: !i.activa });
        aviso(i.activa ? 'Desactivada.' : 'Activada.');
        foco = [i.id, 'alternar'];
        await cargar();
      } catch (e) {
        aviso(mensajeError(e), true);
      }
    });
  }

  function abrir(i, boton) {
    editando = i;
    origen = boton;
    limpiarErrores(dlg);
    $('ed-nombre').value = i.nombre;
    abrirDialogo(dlg);
    $('ed-nombre').focus();
  }
  $('ed-cancelar').addEventListener('click', () => cerrarDialogo(dlg));
  dlg.addEventListener('close', () => { if (!foco && origen?.isConnected) origen.focus(); });
  $('form-editar').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const nombre = $('ed-nombre').value.trim();
    limpiarErrores(dlg);
    if (!nombre) { errorCampo('ed-nombre', 'Escriba un nombre.'); $('ed-nombre').focus(); return; }
    await bloqueando(ev.submitter || dlg.querySelector('button[type=submit]'), async () => {
      try {
        await enviar('PATCH', `${ruta}/${editando.id}`, { nombre });
        foco = [editando.id, 'renombrar'];
        cerrarDialogo(dlg);
        aviso('Nombre actualizado.');
        await cargar();
      } catch (e) {
        errorCampo('ed-nombre', mensajeError(e));
      }
    });
  });

  $('form-nueva').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const nombre = $('c-nombre').value.trim();
    errorCampo('c-nombre', '');
    $('e-general').hidden = true;
    if (!nombre) { errorCampo('c-nombre', 'Escriba un nombre.'); $('c-nombre').focus(); return; }
    await bloqueando(ev.submitter || $('form-nueva').querySelector('button[type=submit]'), async () => {
      try {
        await enviar('POST', ruta, cuerpoAlta(nombre));
        $('c-nombre').value = '';
        foco = ['', 'ninguno'];
        aviso(`Se creó ${singular} «${nombre}».`);
        await cargar();
      } catch (e) {
        if (e.codigo === 'nombre_duplicado' || e.codigo === 'conflicto') errorCampo('c-nombre', 'Ya existe una con ese nombre.');
        else { $('e-general').textContent = mensajeError(e); $('e-general').hidden = false; }
      }
    });
  });
  cargar();
}
