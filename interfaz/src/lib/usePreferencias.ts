import { useCallback, useSyncExternalStore } from 'react';
import {
  guardarPaleta, guardarTema, leerPaleta, leerTema, suscribir, type Paleta, type Tema,
} from './preferencias';

const oyentes = new Set<() => void>();
const avisar = () => oyentes.forEach((o) => o());

function suscribirse(cb: () => void) {
  oyentes.add(cb);
  const baja = oyentes.size === 1 ? suscribir(avisar) : () => {};
  return () => {
    oyentes.delete(cb);
    baja();
  };
}

/** Tema y paleta del dispositivo, sincronizados entre pestañas. */
export function usePreferencias() {
  const tema = useSyncExternalStore(suscribirse, leerTema, () => 'sistema' as Tema);
  const paleta = useSyncExternalStore(suscribirse, leerPaleta, () => 'mono' as Paleta);
  const cambiarTema = useCallback((t: Tema) => {
    guardarTema(t);
    avisar();
  }, []);
  const cambiarPaleta = useCallback((p: Paleta) => {
    guardarPaleta(p);
    avisar();
  }, []);
  return { tema, paleta, cambiarTema, cambiarPaleta };
}
