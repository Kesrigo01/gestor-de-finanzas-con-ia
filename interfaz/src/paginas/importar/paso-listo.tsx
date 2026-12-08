import { Link } from 'react-router';
import { Boton } from '@/components/ui/boton';
import { plural } from '@/lib/texto';
import type { Confirmada } from './paso-previa';
import { textoClasificacion } from './resultado';

export function PasoListo({ r, onOtra }: { r: Confirmada; onOtra: () => void }) {
  return (
    <div className="grid gap-3">
      <p data-testid="resultado" className="m-0 text-base">
        {`Se ${r.nuevas === 1 ? 'importó' : 'importaron'} ${plural(r.nuevas, 'movimiento', 'movimientos')}. ${plural(r.duplicadas, 'fila no se importó', 'filas no se importaron')} porque ya existían o se omitieron.`}
      </p>
      <p role="status" data-testid="resultado-clasificacion" className="m-0 text-[15px]">{textoClasificacion(r.clasificacion)}</p>
      <div className="flex flex-wrap gap-2">
        <Link to="/movimientos" className="cb-btn cb-btn-ink">Ver movimientos</Link>
        <Link to="/" className="cb-btn">Ir al resumen</Link>
        <Boton onClick={onOtra}>Importar otro archivo</Boton>
      </div>
    </div>
  );
}
