/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { ArrowUp } from 'lucide-react';

export interface DeltaProps {
  /** Texto ya formateado, sin signo ("12,5 %"). */
  texto: string;
  sentido: 'sube' | 'baja' | 'igual';
  /** Si subir es bueno (ingreso, balance), malo (gasto) o ni lo uno ni lo otro. */
  tono?: 'bueno' | 'malo' | 'neutro';
}

/**
 * Variación con texto y flecha. En gasto no se hereda «verde = sube»: tono neutro y
 * palabras («más que», «menos que») en el texto que lo acompaña.
 */
export function Delta({ texto, sentido, tono = 'neutro' }: DeltaProps) {
  const neutro = tono === 'neutro' || sentido === 'igual';
  const clase = neutro ? 'is-neutral' : (tono === 'bueno') === (sentido === 'sube') ? '' : 'is-down';
  return (
    <span className={`cb-delta ${clase}`}>
      <ArrowUp size={12} strokeWidth={2.4} aria-hidden="true" className={sentido === 'baja' ? 'rotate-180' : sentido === 'igual' ? 'hidden' : ''} />
      <span className="sr-only">{sentido === 'sube' ? 'sube ' : sentido === 'baja' ? 'baja ' : 'sin cambio '}</span>
      {texto}
    </span>
  );
}
