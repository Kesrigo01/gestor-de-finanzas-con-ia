import { useLocation } from 'react-router';
import { EstadoNoDisponible } from '@/components/ui/estados';
import { Entrada } from '@/components/ui/entrada';
import { paginaDe } from '@/components/marco/navegacion';

/** Pantalla aún no portada a la nueva interfaz (pasos 10a–10e del plan). Sin datos de muestra. */
export default function Pendiente() {
  const { pathname } = useLocation();
  const p = paginaDe(pathname);
  return (
    <Entrada className="cb-pane p-5 max-sm:p-4" etiqueta={p?.titulo ?? 'Pantalla'}>
      <EstadoNoDisponible texto="Esta pantalla todavía está en la interfaz actual. Se portará a la nueva en un paso posterior." />
    </Entrada>
  );
}
