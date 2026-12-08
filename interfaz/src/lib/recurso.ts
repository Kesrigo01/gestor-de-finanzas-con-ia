import { useCallback, useEffect, useRef, useState } from 'react';

export type EstadoRecurso<T> =
  | { estado: 'cargando'; datos: T | null; error: null }
  | { estado: 'listo'; datos: T; error: null }
  | { estado: 'error'; datos: T | null; error: unknown };

interface Resultado<T> {
  clave: string;
  recargando: boolean;
  datos: T | null;
  error: unknown;
  fallo: boolean;
}

/**
 * Carga un recurso. Un contador de secuencia descarta las respuestas de peticiones
 * antiguas (clave cambiada o reintento) y las de un componente desmontado.
 * No aborta la petición; conserva los datos previos mientras recarga.
 * Al cambiar la clave el estado pasa a «cargando» por derivación, sin setState en el efecto.
 */
export function useRecurso<T>(clave: string, carga: () => Promise<T>) {
  const secuencia = useRef(0);
  const cargaRef = useRef(carga);
  const [res, setRes] = useState<Resultado<T>>({ clave: '', recargando: true, datos: null, error: null, fallo: false });

  useEffect(() => {
    cargaRef.current = carga;
  });

  const lanzar = useCallback((k: string) => {
    const mia = ++secuencia.current;
    cargaRef.current().then(
      (datos) => {
        if (mia === secuencia.current) setRes({ clave: k, recargando: false, datos, error: null, fallo: false });
      },
      (error: unknown) => {
        if (mia === secuencia.current) setRes((r) => ({ clave: k, recargando: false, datos: r.datos, error, fallo: true }));
      },
    );
  }, []);

  useEffect(() => {
    lanzar(clave);
    return () => {
      secuencia.current += 1; // desmontaje o cambio de clave: lo en vuelo queda obsoleto
    };
  }, [clave, lanzar]);

  const reintentar = useCallback(() => {
    setRes((r) => ({ ...r, recargando: true, fallo: false, error: null }));
    lanzar(clave);
  }, [clave, lanzar]);

  const estado: EstadoRecurso<T> =
    res.clave !== clave || res.recargando
      ? { estado: 'cargando', datos: res.datos, error: null }
      : res.fallo
        ? { estado: 'error', datos: res.datos, error: res.error }
        : { estado: 'listo', datos: res.datos as T, error: null };

  return { ...estado, reintentar };
}
