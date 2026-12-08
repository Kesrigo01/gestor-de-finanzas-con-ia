import { m } from 'motion/react';
import { X } from 'lucide-react';
import { useEffect, useId, useRef, type ReactNode } from 'react';
import { SUAVE, useT } from '@/lib/movimiento';
import { cn } from '@/lib/utils';

interface HojaProps {
  abierta: boolean;
  onCerrar: () => void;
  titulo: string;
  children: ReactNode;
  /** `abajo`: hoja inferior (móvil); `derecha`: panel lateral. */
  lado?: 'abajo' | 'derecha';
}

/**
 * Diálogo modal con <dialog> nativo: trampa de foco, fondo inerte, Escape y retorno del foco
 * al elemento que lo abrió los pone el navegador. Título enlazado con aria-labelledby.
 */
export function Hoja({ abierta, onCerrar, titulo, children, lado = 'abajo' }: HojaProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const idTitulo = useId();
  const T = useT();

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (abierta && !d.open) d.showModal();
    if (!abierta && d.open) d.close();
  }, [abierta]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={idTitulo}
      className="cb-dialog fixed inset-0 z-50 h-[100dvh] w-full"
      onClose={onCerrar}
      onCancel={(e) => { e.preventDefault(); onCerrar(); }}
      onClick={(e) => { if (e.target === ref.current) onCerrar(); }}
    >
      {abierta ? (
        <m.div
          className={cn(
            'cb-float cb-scroll absolute overflow-y-auto p-3 text-[var(--cb-text)]',
            lado === 'abajo'
              ? 'inset-x-3 bottom-3 mx-auto max-h-[calc(100dvh-24px)] max-w-[420px] rounded-[24px]'
              : 'inset-y-3 right-3 w-[min(460px,calc(100vw-24px))] rounded-[24px]',
          )}
          initial={{ opacity: 0, y: lado === 'abajo' ? 16 : 0, x: lado === 'derecha' ? 24 : 0 }}
          animate={{ opacity: 1, y: 0, x: 0 }}
          transition={T({ duration: 0.3, ease: SUAVE })}
        >
          <div className="flex items-center justify-between px-2.5 pb-1 pt-1">
            <h2 id={idTitulo} className="text-base font-bold">{titulo}</h2>
            <button type="button" onClick={onCerrar} aria-label="Cerrar" className="cb-muted grid h-11 w-11 place-items-center rounded-full hover:bg-[var(--cb-well)] hover:text-[var(--cb-text)]">
              <X size={18} aria-hidden="true" />
            </button>
          </div>
          {children}
        </m.div>
      ) : null}
    </dialog>
  );
}
