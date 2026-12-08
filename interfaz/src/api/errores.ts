/** Error de la API a partir de application/problem+json. Nunca guarda el cuerpo crudo. */
export interface ErrorCampo {
  campo: string;
  tipo: string;
}

export class ErrorApi extends Error {
  readonly estado: number;
  readonly codigo: string;
  readonly errores: readonly ErrorCampo[];

  constructor(estado: number, codigo: string, titulo: string, errores: readonly ErrorCampo[] = []) {
    super(titulo);
    this.name = 'ErrorApi';
    this.estado = estado;
    this.codigo = codigo;
    this.errores = errores;
  }
}

const MENSAJES: Record<string, string> = {
  red: 'No se pudo conectar con el servidor. Revise que la aplicación esté en marcha.',
  respuesta_inesperada: 'El servidor respondió algo que la aplicación no entiende. Recargue la página.',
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
  no_encontrado: 'No se encontró lo que busca.',
};

/** Mensaje para la persona usuaria; nunca el cuerpo de la respuesta. */
export function mensajeError(e: unknown): string {
  if (e instanceof ErrorApi) return MENSAJES[e.codigo] ?? 'Ocurrió un error.';
  return 'Ocurrió un error inesperado.';
}

/** Convierte un cuerpo problem+json (desconocido) en ErrorApi, tomando solo campos conocidos. */
export function desdeProblema(estado: number, cuerpo: unknown): ErrorApi {
  const o = typeof cuerpo === 'object' && cuerpo !== null ? (cuerpo as Record<string, unknown>) : {};
  const codigo = typeof o.codigo === 'string' ? o.codigo : 'error_http';
  const titulo = typeof o.title === 'string' ? o.title : 'Error';
  const errores: ErrorCampo[] = Array.isArray(o.errores)
    ? o.errores.flatMap((x: unknown) => {
        const c = typeof x === 'object' && x !== null ? (x as Record<string, unknown>) : {};
        return typeof c.campo === 'string' && typeof c.tipo === 'string' ? [{ campo: c.campo, tipo: c.tipo }] : [];
      })
    : [];
  return new ErrorApi(estado, codigo, titulo, errores);
}
