import { useRef } from 'react';
import { enviar } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { EstadoCarga, EstadoError, EstadoVacio } from '@/components/ui/estados';
import { Etiqueta } from '@/components/ui/etiqueta';
import { Cabecera, Celda, Cuerpo, Fila, Tabla, Th } from '@/components/ui/tabla';
import { useToast } from '@/components/ui/toast';
import { formatearFraccionComoPorcentaje } from '@/lib/formato';
import { todas } from '@/lib/lista';
import { useRecurso } from '@/lib/recurso';
import { fechaSegura } from '@/lib/texto';
import type { Categoria, Transaccion } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { useFoco } from '@/lib/useFoco';

/** Movimientos con una categoría sugerida por la IA, pendientes de aceptar. */
export function Sugerencias({ version, onCambio }: { version: number; onCambio: () => void }) {
  const datos = useRecurso(`sugerencias-${version}`, () => Promise.all([todas<Transaccion>('/transacciones', { con_sugerencia: true }), todas<Categoria>('/categorias')]));
  const zona = useRef<HTMLDivElement>(null);
  const pedirFoco = useFoco(zona, datos.estado === 'listo');
  const toast = useToast();
  const acciones = useAcciones();

  async function aceptar(t: Transaccion) {
    await acciones.ejecutar(`aceptar:${t.id}`, async () => {
      try {
        await enviar('POST', `/transacciones/${t.id}/sugerencia/aceptar`, { recordar: true });
        toast.avisar('Sugerencia aceptada. Se recordará para movimientos parecidos.');
        pedirFoco('[data-accion="aceptar"]', '#preparar-clasificacion');
        onCambio();
      } catch (e) {
        toast.fallar(mensajeError(e));
      }
    });
  }

  if (datos.estado === 'error' && !datos.datos) return <EstadoError mensaje={mensajeError(datos.error)} onReintentar={datos.reintentar} />;
  if (!datos.datos) return <EstadoCarga etiqueta="Cargando sugerencias…" />;
  const [items, categorias] = datos.datos;
  const nombre = (id: string | null | undefined) => categorias.find((c) => c.id === id)?.nombre ?? '(categoría desconocida)';
  return (
    <div ref={zona} aria-live="polite" aria-busy={datos.estado === 'cargando' || undefined}>
      {datos.estado === 'error' ? <EstadoError mensaje={mensajeError(datos.error)} onReintentar={datos.reintentar} /> : null}
      {items.length === 0 ? (
        <EstadoVacio titulo="No hay sugerencias" texto="Las sugerencias aparecen cuando la IA no está segura de una categoría." />
      ) : (
        <Tabla titulo="Movimientos con una categoría sugerida">
          <Cabecera><Th>Fecha</Th><Th>Descripción</Th><Th>Sugerencia</Th><Th>Acciones</Th></Cabecera>
          <Cuerpo>
            {items.map((t) => (
              <Fila key={t.id}>
                <Celda etiqueta="Fecha">{fechaSegura(t.fecha)}</Celda>
                <Celda etiqueta="Descripción">{t.descripcion}</Celda>
                <Celda etiqueta="Sugerencia">
                  {nombre(t.categoria_sugerida_id)}{' '}
                  {t.confianza_sugerida ? <Etiqueta tono="aviso">{`Confianza ${formatearFraccionComoPorcentaje(t.confianza_sugerida)}`}</Etiqueta> : null}
                </Celda>
                <Celda etiqueta="Acciones">
                  <Boton pequeno variante="tinta" data-accion="aceptar" disabled={acciones.ocupada(`aceptar:${t.id}`)} aria-label={`Aceptar la sugerencia ${nombre(t.categoria_sugerida_id)} para «${t.descripcion}»`} onClick={() => void aceptar(t)}>
                    Aceptar
                  </Boton>
                </Celda>
              </Fila>
            ))}
          </Cuerpo>
        </Tabla>
      )}
    </div>
  );
}
