/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { animate, m, useMotionValue, useTransform } from 'motion/react';
import { useEffect, useState } from 'react';
import { useReducir } from '@/lib/movimiento';

interface CuentaProps {
  /** Valor numérico solo para la animación. */
  valor: number;
  /** Texto final exacto, tal como lo da el servidor ya formateado. */
  texto: string;
  /** Formato de los valores intermedios (decorativos, ocultos al lector de pantalla). */
  formato: (n: number) => string;
  duracion?: number;
  retraso?: number;
  className?: string;
}

/**
 * Cifra que cuenta hasta su valor. El texto accesible y el cuadro final son exactos;
 * los intermedios van en una capa aria-hidden. Con movimiento reducido, directo.
 */
export function Cuenta({ valor, texto, formato, duracion = 0.7, retraso = 0, className }: CuentaProps) {
  const reducir = useReducir();
  const mv = useMotionValue(0);
  const intermedio = useTransform(mv, formato);
  const [hecho, setHecho] = useState<string | null>(null);

  useEffect(() => {
    if (reducir) return;
    const c = animate(mv, valor, { duration: duracion, delay: retraso, ease: [0.33, 1, 0.68, 1], onComplete: () => setHecho(texto) });
    return () => c.stop();
  }, [valor, texto, duracion, retraso, reducir, mv]);

  const final = reducir || hecho === texto;
  return (
    <span className={className}>
      <span className="sr-only">{texto}</span>
      <span aria-hidden="true">{final ? texto : <m.span>{intermedio}</m.span>}</span>
    </span>
  );
}
