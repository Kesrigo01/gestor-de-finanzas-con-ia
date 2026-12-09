import { Link } from 'react-router';
import { obtener } from '@/api/cliente';
import { Bloque } from '@/components/marco/vista-estado';
import { useVista } from '@/lib/resumen-recurso';
import { desescapar } from '@/lib/texto';
import type { ConsejosMes, ResumenMes } from '@/lib/tipos-api';

/** Texto del resumen ya guardado (no genera nada; generar vive en Consejos). */
export function PanelResumenTexto({ mes }: { mes: string }) {
  const v = useVista(`rt:${mes}`, () => obtener<ResumenMes>(`/resumenes/${mes}`), (x) => x.mes === mes);
  return (
    <Bloque vista={v} alto={96}>
      {(x) => (
        <div className="grid justify-items-start gap-2 text-sm">
          {x.texto ? <p data-testid="panel-resumen-texto" className="m-0">{desescapar(x.texto)}</p> : <p className="cb-muted m-0">{x.datos.tiene_datos ? 'Aún no se generó el resumen de este mes.' : 'Sin movimientos en este mes.'}</p>}
          {x.desactualizado ? <p role="status" className="m-0 font-semibold">Desactualizado: los movimientos cambiaron.</p> : null}
          <Link to={`/consejos?mes=${mes}`} className="cb-btn">{x.texto ? 'Ver detalle' : 'Generar resumen'}</Link>
        </div>
      )}
    </Bloque>
  );
}

export function PanelConsejos({ mes }: { mes: string }) {
  const v = useVista(`ct:${mes}`, () => obtener<ConsejosMes>('/consejos', { mes }), (x) => x.mes === mes);
  return (
    <Bloque vista={v} alto={96}>
      {(x) => {
        const activos = x.items.filter((c) => c.estado === 'activo');
        return (
          <div className="grid justify-items-start gap-2 text-sm">
            {x.estado === 'no_disponible' ? <p className="cb-muted m-0">Los consejos se generan solo para meses completos.</p>
              : x.items.length === 0 ? <p className="cb-muted m-0">{x.estado === 'sin_generar' ? `Hay ${x.detectados} por generar.` : 'Nada que aconsejar este mes.'}</p>
                : <p data-testid="panel-consejos-n" className="m-0">{activos.length === 1 ? '1 consejo activo.' : `${activos.length} consejos activos.`}</p>}
            <Link to={`/consejos?mes=${mes}`} className="cb-btn">Ver consejos</Link>
          </div>
        );
      }}
    </Bloque>
  );
}
