import { useState } from 'react';
import { obtener } from '@/api/cliente';
import { Entrada } from '@/components/ui/entrada';
import { useRecurso } from '@/lib/recurso';
import type { Consumo } from '@/lib/tipos-api';
import { EstadoIA } from './estado-ia';
import { Pendientes } from './pendientes';
import { Sugerencias } from './sugerencias';

export default function Clasificacion() {
  const [version, setVersion] = useState(0);
  const consumo = useRecurso(`consumo-${version}`, () => obtener<Consumo>('/ia/consumo'));
  const refrescar = () => setVersion((v) => v + 1);
  return (
    <div className="grid gap-4">
      <Entrada className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Estado y consumo de la IA">
        <h2 className="m-0 text-lg font-bold">Estado y consumo de la IA</h2>
        <EstadoIA estado={consumo.estado} datos={consumo.datos} error={consumo.error} onReintentar={consumo.reintentar} />
      </Entrada>
      <Entrada i={1} className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Sugerencias por revisar">
        <h2 className="m-0 text-lg font-bold">Sugerencias por revisar</h2>
        <p className="cb-muted m-0 text-[15px]">
          Cuando la IA no está segura, deja una sugerencia en lugar de asignar la categoría. Al aceptarla se convierte en su corrección y se recuerda para movimientos parecidos.
        </p>
        <Sugerencias version={version} onCambio={refrescar} />
      </Entrada>
      <Entrada i={2} className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Clasificar movimientos pendientes">
        <h2 className="m-0 text-lg font-bold">Clasificar movimientos pendientes</h2>
        <Pendientes onEjecutada={refrescar} />
      </Entrada>
    </div>
  );
}
