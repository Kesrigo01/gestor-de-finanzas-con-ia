// Cliente de la API JSON. Las escrituras llevan X-App-Request; el navegador añade Origin.
const BASE = '/api/v1';

export class ErrorApi extends Error {
  constructor(estado, codigo, titulo, errores = []) {
    super(titulo);
    this.estado = estado;
    this.codigo = codigo;
    this.errores = errores;
  }
}

const MENSAJES = {
  red: 'No se pudo conectar con el servidor. Revise que la aplicación esté en marcha.',
  nombre_duplicado: 'Ya existe un registro con ese nombre.',
  categoria_no_aplica: 'La categoría no corresponde al tipo del movimiento.',
  categoria_inactiva: 'La categoría está inactiva.',
  cuenta_inactiva: 'La cuenta está inactiva.',
  importe_cero: 'El importe no puede ser cero.',
  transaccion_anulada: 'El movimiento está anulado y no se puede editar.',
  archivo_duplicado: 'Este archivo ya se importó en esa cuenta. Reimportarlo no agrega nada.',
  archivo_vacio: 'El archivo no contiene filas.',
  archivo_demasiado_grande: 'El archivo supera el límite de 5 MB.',
  perfil_inactivo: 'Ese perfil ya no es la versión activa.',
  decision_pendiente: 'Decida qué hacer con los posibles duplicados antes de confirmar.',
  errores_sin_aceptar: 'Hay filas con error: marque que acepta omitirlas.',
  importacion_vencida: 'La previa venció. Vuelva a cargar el archivo.',
  importacion_descartada: 'La importación fue descartada.',
  origen_no_permitido: 'Abra la aplicación desde localhost, puerto 8000.',
  regla_duplicada: 'Ya existe una regla con ese patrón.',
  patron_invalido: 'El patrón debe tener letras (los números largos se ignoran).',
  sin_sugerencia: 'El movimiento ya no tiene una sugerencia.',
  rango_invalido: 'El rango de meses no es válido.',
  validacion: 'Hay datos que no son válidos. Revise el formulario.',
  error_interno: 'Ocurrió un error interno. Intente de nuevo.',
  base_datos_no_disponible: 'La base de datos no está disponible.',
};

export function mensajeError(e) {
  if (e instanceof ErrorApi) return MENSAJES[e.codigo] || e.message || 'Ocurrió un error.';
  return 'Ocurrió un error inesperado.';
}

function consulta(params) {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== '' && v !== false) q.set(k, String(v));
  }
  const s = q.toString();
  return s ? `?${s}` : '';
}

export async function llamar(metodo, ruta, opciones = {}) {
  return (await llamarConCabeceras(metodo, ruta, opciones)).cuerpo;
}

export async function llamarConCabeceras(metodo, ruta, { json, form, params } = {}) {
  const opciones = { method: metodo, headers: { Accept: 'application/json' } };
  if (metodo !== 'GET') opciones.headers['X-App-Request'] = '1';
  if (json !== undefined) {
    opciones.headers['Content-Type'] = 'application/json';
    opciones.body = JSON.stringify(json);
  } else if (form) {
    opciones.body = form; // multipart: el navegador fija el límite
  }
  let r;
  try {
    r = await fetch(BASE + ruta + consulta(params), opciones);
  } catch {
    throw new ErrorApi(0, 'red', 'Sin conexión');
  }
  if (r.status === 204) return { cuerpo: null, cabeceras: r.headers };
  let cuerpo = null;
  try {
    cuerpo = await r.json();
  } catch {
    cuerpo = null;
  }
  if (!r.ok) {
    throw new ErrorApi(r.status, cuerpo?.codigo || 'error_http', cuerpo?.title || 'Error', cuerpo?.errores || []);
  }
  return { cuerpo, cabeceras: r.headers };
}

export const obtener = (ruta, params) => llamar('GET', ruta, { params });
export const enviar = (metodo, ruta, json) => llamar(metodo, ruta, { json });

// Recorre todas las páginas de una lista con cursor.
export async function todas(ruta, params = {}) {
  const items = [];
  let cursor = null;
  do {
    const p = await obtener(ruta, { ...params, limite: 200, cursor });
    items.push(...p.items);
    cursor = p.siguiente;
  } while (cursor);
  return items;
}
