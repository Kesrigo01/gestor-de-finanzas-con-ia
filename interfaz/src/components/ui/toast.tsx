/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { AnimatePresence, m } from 'motion/react';
import { Check, TriangleAlert, X } from 'lucide-react';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { SUAVE, useT } from '@/lib/movimiento';

interface Aviso { id: number; texto: string; error: boolean }
interface ApiToast { avisar: (texto: string) => void; fallar: (texto: string) => void }

const Ctx = createContext<ApiToast | null>(null);
export const DURACION_EXITO_MS = 6000;

export function useToast(): ApiToast {
  const c = useContext(Ctx);
  if (!c) throw new Error('useToast requiere <ProveedorToast>');
  return c;
}

function Item({ a, cerrar }: { a: Aviso; cerrar: (id: number) => void }) {
  const T = useT();
  useEffect(() => {
    if (a.error) return; // los errores persisten hasta que se cierran
    const t = window.setTimeout(() => cerrar(a.id), DURACION_EXITO_MS);
    return () => window.clearTimeout(t);
  }, [a.id, a.error, cerrar]);
  return (
    <m.div
      role={a.error ? 'alert' : 'status'}
      className="pointer-events-auto flex max-w-[min(420px,calc(100vw-24px))] items-center gap-2.5 rounded-full bg-[var(--cb-pill)] py-1.5 pl-2.5 pr-1.5 text-sm font-semibold text-[var(--cb-on-pill)] shadow-[var(--cb-shadow-pop)]"
      initial={{ opacity: 0, y: 16, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 8, scale: 0.98, transition: { duration: 0.15 } }}
      transition={T({ duration: 0.35, ease: SUAVE })}
    >
      <span className={`grid h-[26px] w-[26px] flex-none place-items-center rounded-full text-[#14202a] ${a.error ? 'bg-[var(--cb-coral)]' : 'bg-[var(--cb-mint)]'}`}>
        {a.error ? <TriangleAlert size={14} aria-hidden="true" /> : <Check size={14} strokeWidth={2.4} aria-hidden="true" />}
      </span>
      <span className="py-1">{a.texto}</span>
      <button type="button" onClick={() => cerrar(a.id)} aria-label="Cerrar aviso" className="grid h-11 w-11 flex-none place-items-center rounded-full hover:bg-white/15">
        <X size={16} aria-hidden="true" />
      </button>
    </m.div>
  );
}

export function ProveedorToast({ children }: { children: ReactNode }) {
  const [avisos, setAvisos] = useState<Aviso[]>([]);
  const cerrar = useCallback((id: number) => setAvisos((x) => x.filter((a) => a.id !== id)), []);
  const poner = useCallback((texto: string, error: boolean) => {
    setAvisos((x) => [...x.slice(-3), { id: Date.now() + Math.random(), texto, error }]);
  }, []);
  const api = useMemo<ApiToast>(() => ({ avisar: (t) => poner(t, false), fallar: (t) => poner(t, true) }), [poner]);
  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed inset-x-3 bottom-[92px] z-[90] grid justify-items-center gap-2 lg:bottom-[18px]" role="region" aria-label="Avisos">
        <AnimatePresence>{avisos.map((a) => <Item key={a.id} a={a} cerrar={cerrar} />)}</AnimatePresence>
      </div>
    </Ctx.Provider>
  );
}
