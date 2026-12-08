import { EstadoNoDisponible } from '@/components/ui/estados';
import { Celda, CeldaTitulo, Fila, Tabla } from '@/components/marco/tabla';
import { formatearMes } from '@/lib/formato';
import { copExacto } from '@/lib/resumen-formato';
import type { RealPrevisto } from './tipos';

/** Gasto real por mes; el previsto es de t6 y hoy llega como «no disponible». */
export function RealPrevistoBloque({ datos }: { datos: RealPrevisto }) {
  const hay = datos.meses.some((m) => m.tiene_datos);
  return (
    <>
      <EstadoNoDisponible texto="El previsto se calculará en una próxima versión. Mientras tanto se muestra el gasto real; el presupuesto se compara por categoría arriba." />
      {hay ? (
        <Tabla titulo="Gasto real; previsto aún no disponible" columnas={[{ titulo: 'Mes' }, { titulo: 'Gasto real', numerica: true }, { titulo: 'Previsto' }]}>
          {datos.meses.map((m) => (
            <Fila key={m.mes}>
              <CeldaTitulo>{formatearMes(m.mes)}</CeldaTitulo>
              <Celda etiqueta="Gasto real" numerica>{m.tiene_datos && m.real !== null ? copExacto(m.real) : 'Sin datos'}</Celda>
              <Celda etiqueta="Previsto">Aún no disponible</Celda>
            </Fila>
          ))}
        </Tabla>
      ) : (
        <p className="cb-muted mt-2 text-sm">Aún no hay gasto en estos meses.</p>
      )}
    </>
  );
}
