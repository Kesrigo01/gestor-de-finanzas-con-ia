import { Link } from 'react-router';
import { Entrada } from '@/components/ui/entrada';

export default function NoEncontrada() {
  return (
    <Entrada className="cb-pane grid justify-items-start gap-3 p-5 max-sm:p-4" etiqueta="Página no encontrada">
      <p className="text-base font-semibold">No existe esta página.</p>
      <p className="cb-muted text-sm">Revise la dirección o vuelva al resumen.</p>
      <Link to="/" className="cb-btn cb-btn-ink">Ir al resumen</Link>
    </Entrada>
  );
}
