/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 */
import { Moon, Sun } from 'lucide-react';
import { useRef } from 'react';
import { usePreferencias } from '@/lib/usePreferencias';
import { useReducir } from '@/lib/movimiento';
import { temaOscuro } from '@/lib/preferencias';

/** Alterna claro/oscuro. Con View Transitions, revela el tema nuevo en círculo; con movimiento reducido, cambia al instante. */
export function BotonTema({ className = '' }: { className?: string }) {
  const { tema, cambiarTema } = usePreferencias();
  const reducir = useReducir();
  const ref = useRef<HTMLButtonElement>(null);
  const oscuro = temaOscuro(tema);

  const alternar = () => {
    const siguiente = oscuro ? 'claro' : 'oscuro';
    const doc = document as Document & { startViewTransition?: (cb: () => void) => { ready: Promise<void> } };
    const btn = ref.current;
    if (!doc.startViewTransition || reducir || !btn) {
      cambiarTema(siguiente);
      return;
    }
    const r = btn.getBoundingClientRect();
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    const fin = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    doc.startViewTransition(() => cambiarTema(siguiente)).ready.then(() => {
      document.documentElement.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${fin}px at ${x}px ${y}px)`] },
        { duration: 560, easing: 'cubic-bezier(.65,0,.35,1)', pseudoElement: '::view-transition-new(root)' },
      );
    }).catch(() => { /* el barrido es decoración */ });
  };

  const Icono = oscuro ? Sun : Moon;
  return (
    <button ref={ref} type="button" onClick={alternar} aria-label={oscuro ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro'} className={`cb-dock-btn ${className}`}>
      <Icono size={18} aria-hidden="true" />
      <span className="cb-tipr" aria-hidden="true">Tema</span>
    </button>
  );
}
