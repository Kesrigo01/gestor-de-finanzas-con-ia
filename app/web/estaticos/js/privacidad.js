import { enviar, mensajeError, obtener } from './api.js';
import { $, aviso, bloqueando, errorCampo, estadoCargando, estadoError, ocultarEstado } from './ui.js';

const estado = $('estado');

async function cargar() {
  estadoCargando(estado);
  try {
    const r = await obtener('/ajustes/privacidad');
    $('p-palabras').value = r.palabras_ocultar.join('\n');
    ocultarEstado(estado);
  } catch (e) {
    estadoError(estado, e, cargar);
  }
}

$('form-privacidad').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  errorCampo('p-palabras', '');
  const lineas = $('p-palabras').value.split('\n').map((x) => x.trim()).filter(Boolean);
  const corta = lineas.find((x) => x.length < 2 || x.length > 60);
  if (corta !== undefined) {
    errorCampo('p-palabras', `«${corta.slice(0, 20)}»: cada línea debe tener de 2 a 60 caracteres.`);
    $('p-palabras').focus();
    return;
  }
  if (lineas.length > 100) {
    errorCampo('p-palabras', 'Máximo 100 líneas.');
    $('p-palabras').focus();
    return;
  }
  await bloqueando($('p-guardar'), async () => {
    try {
      const r = await enviar('PUT', '/ajustes/privacidad', { palabras_ocultar: lineas });
      $('p-palabras').value = r.palabras_ocultar.join('\n');
      aviso('Guardado. Se aplica a los próximos envíos.');
    } catch (e) {
      errorCampo('p-palabras', mensajeError(e));
      $('p-palabras').focus();
    }
  });
});
cargar();
