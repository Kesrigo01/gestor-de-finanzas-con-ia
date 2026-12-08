import { useRef, type ReactNode } from 'react';
import { useFocoAlMontar } from '@/lib/useFoco';
import { Boton } from './boton';
import { Hoja } from './hoja';

interface Props {
  abierta: boolean;
  titulo: string;
  /** Pregunta concreta (se muestra como texto). */
  pregunta: string;
  detalle?: ReactNode;
  etiquetaOk: string;
  etiquetaNo: string;
  ocupado?: boolean;
  onOk: () => void;
  onNo: () => void;
}

/** Confirmación de una acción destructiva sobre <dialog> modal. El foco inicial está en «cancelar». */
function Contenido({ pregunta, detalle, etiquetaOk, etiquetaNo, ocupado = false, onOk, onNo }: Omit<Props, 'abierta' | 'titulo'>) {
  const ref = useRef<HTMLDivElement>(null);
  useFocoAlMontar(ref, '[data-foco]');
  return (
      <div ref={ref} className="grid gap-3 px-2.5 pb-2.5 pt-1">
        <p className="m-0 text-base">{pregunta}</p>
        {detalle ? <p className="cb-muted m-0 text-[15px]">{detalle}</p> : null}
        <div className="flex flex-wrap gap-2">
          <Boton variante="tinta" onClick={onOk} disabled={ocupado} aria-busy={ocupado || undefined}>{etiquetaOk}</Boton>
          <Boton onClick={onNo} data-foco="">{etiquetaNo}</Boton>
        </div>
      </div>
  );
}

export function Confirmacion({ abierta, titulo, ...resto }: Props) {
  return (
    <Hoja abierta={abierta} onCerrar={resto.onNo} titulo={titulo}>
      <Contenido {...resto} />
    </Hoja>
  );
}
