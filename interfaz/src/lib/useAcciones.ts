import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Evita el doble envío: una acción con la misma clave no se lanza dos veces mientras una está en
 * curso (la guarda es síncrona, no espera a que React repinte). Tras desmontar no actualiza estado.
 */
export function useAcciones() {
  const enCurso = useRef(new Set<string>());
  const montado = useRef(false);
  const [ocupadas, setOcupadas] = useState<ReadonlySet<string>>(new Set());

  useEffect(() => {
    montado.current = true;
    return () => {
      montado.current = false;
    };
  }, []);

  const ejecutar = useCallback(async <T,>(clave: string, accion: () => Promise<T>): Promise<T | undefined> => {
    if (enCurso.current.has(clave)) return undefined;
    enCurso.current.add(clave);
    if (montado.current) setOcupadas(new Set(enCurso.current));
    try {
      return await accion();
    } finally {
      enCurso.current.delete(clave);
      if (montado.current) setOcupadas(new Set(enCurso.current));
    }
  }, []);

  const ocupada = useCallback((clave: string) => ocupadas.has(clave), [ocupadas]);
  return { ejecutar, ocupada, hayOcupadas: ocupadas.size > 0 };
}

export function useMontado() {
  const montado = useRef(false);
  useEffect(() => {
    montado.current = true;
    return () => {
      montado.current = false;
    };
  }, []);
  return montado;
}
