import { obtener } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Entrada } from '@/components/ui/entrada';
import { EstadoCarga, EstadoError } from '@/components/ui/estados';
import { SelectorPaleta } from '@/components/ui/selector-paleta';
import { Segmentado } from '@/components/ui/segmentado';
import { EstadoIA } from '@/paginas/clasificacion/estado-ia';
import { usePreferencias } from '@/lib/usePreferencias';
import { useRecurso } from '@/lib/recurso';
import type { Consumo } from '@/lib/tipos-api';
import { Privacidad } from './privacidad';

export default function Ajustes() {
  const prefs = usePreferencias();
  const privacidad = useRecurso('privacidad', () => obtener<{ palabras_ocultar: string[] }>('/ajustes/privacidad'));
  const consumo = useRecurso('consumo', () => obtener<Consumo>('/ia/consumo'));
  return (
    <div className="grid gap-4">
      <Entrada className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Palabras ocultas">
        <h2 className="m-0 text-lg font-bold">Palabras ocultas</h2>
        {privacidad.estado === 'error' ? (
          <EstadoError mensaje={mensajeError(privacidad.error)} onReintentar={privacidad.reintentar} />
        ) : privacidad.estado === 'cargando' || !privacidad.datos ? (
          <EstadoCarga etiqueta="Cargando las palabras ocultas…" />
        ) : (
          <Privacidad inicial={privacidad.datos.palabras_ocultar} />
        )}
      </Entrada>
      <Entrada i={1} className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Apariencia">
        <h2 className="m-0 text-lg font-bold">Apariencia</h2>
        <p className="cb-muted m-0 text-[15px]">Se guarda solo en este dispositivo.</p>
        <Segmentado
          etiqueta="Tema"
          valor={prefs.tema}
          onCambio={prefs.cambiarTema}
          items={[{ id: 'claro', etiqueta: 'Claro' }, { id: 'oscuro', etiqueta: 'Oscuro' }, { id: 'sistema', etiqueta: 'Sistema' }]}
        />
        <SelectorPaleta valor={prefs.paleta} onCambio={prefs.cambiarPaleta} />
      </Entrada>
      <Entrada i={2} className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Estado de la IA">
        <h2 className="m-0 text-lg font-bold">Estado de la IA</h2>
        <p className="cb-muted m-0 text-[15px]">Solo lectura. La IA se configura en el archivo de entorno de la aplicación, no desde aquí.</p>
        <EstadoIA estado={consumo.estado} datos={consumo.datos} error={consumo.error} onReintentar={consumo.reintentar} />
      </Entrada>
    </div>
  );
}
