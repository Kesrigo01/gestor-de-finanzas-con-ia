/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { Info } from 'lucide-react';
import { useId, useState } from 'react';

/** Ayuda contextual: botón de 44 px con aria-expanded; el texto se despliega en línea y sirve con tacto. */
export function InfoPunto({ texto, etiqueta = 'Más información' }: { texto: string; etiqueta?: string }) {
  const id = useId();
  const [abierto, setAbierto] = useState(false);
  return (
    <span className="relative inline-flex">
      <button
        type="button"
        className="cb-faint -m-3 inline-grid h-11 w-11 place-items-center rounded-full"
        aria-expanded={abierto}
        aria-controls={id}
        aria-label={etiqueta}
        onClick={() => setAbierto((a) => !a)}
        onKeyDown={(e) => { if (e.key === 'Escape') setAbierto(false); }}
        onBlur={() => setAbierto(false)}
      >
        <Info size={15} aria-hidden="true" />
      </button>
      <span
        id={id}
        role="note"
        hidden={!abierto}
        className="cb-float absolute left-0 top-[calc(100%+8px)] z-20 w-[min(260px,70vw)] rounded-xl p-3 text-sm font-medium"
      >
        {texto}
      </span>
    </span>
  );
}
