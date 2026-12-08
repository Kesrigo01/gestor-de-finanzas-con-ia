import { useSyncExternalStore } from 'react';

/**
 * Contador de cambios de las palabras ocultas hechos en esta sesión. Una previa de envío a la IA
 * guarda la versión con que se creó: si cambia, deja de valer y hay que pedir otra.
 */
let version = 0;
const oyentes = new Set<() => void>();

export function notificarPrivacidadCambiada(): void {
  version += 1;
  oyentes.forEach((o) => o());
}

export const versionPrivacidad = (): number => version;

export function useVersionPrivacidad(): number {
  return useSyncExternalStore(
    (cb) => {
      oyentes.add(cb);
      return () => oyentes.delete(cb);
    },
    versionPrivacidad,
    () => 0,
  );
}
