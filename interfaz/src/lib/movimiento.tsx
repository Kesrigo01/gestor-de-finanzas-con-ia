import { domAnimation, LazyMotion, MotionConfig, useReducedMotion, type Transition } from 'motion/react';
import { useCallback, type ReactNode } from 'react';

/** Curvas de Corbel: llegan rápido y se asientan despacio; sin rebote. */
export const EXPO: [number, number, number, number] = [0.16, 1, 0.3, 1];
export const IN_OUT: [number, number, number, number] = [0.65, 0, 0.35, 1];
export const SUAVE: [number, number, number, number] = [0.22, 1, 0.36, 1];
export const BACK_SUAVE = SUAVE;

/** LazyMotion estricto (solo componentes `m`, sin `layout`) y respeto de prefers-reduced-motion. */
export function ProveedorMovimiento({ children }: { children: ReactNode }) {
  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user">{children}</MotionConfig>
    </LazyMotion>
  );
}

export function useReducir(): boolean {
  return useReducedMotion() ?? false;
}

/** Con movimiento reducido: sin retardos ni duración. */
export function useT() {
  const reducir = useReducir();
  return useCallback((t: Transition): Transition => (reducir ? { duration: 0, delay: 0 } : t), [reducir]);
}
