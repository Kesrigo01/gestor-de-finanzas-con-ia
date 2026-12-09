import { useEffect, useRef, useState } from 'react';
import { enviar } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Casilla } from '@/components/ui/casilla';
import { useAcciones } from '@/lib/useAcciones';
import type { IaEstadoGen, PreviaIA } from '@/lib/tipos-api';
import { MOTIVOS } from '../clasificacion/estado-ia';

export const RESULTADOS_IA: Record<IaEstadoGen, string> = {
  usada: 'La IA redactó el texto con lo que usted aprobó.',
  cache: 'Se usó una respuesta guardada: no hubo envío ni costo.',
  deshabilitada: 'La IA no se usó: el texto salió de una plantilla local.',
  tope_agotado: 'Se alcanzó el tope mensual de la IA: el texto salió de una plantilla local.',
  bloqueada: 'La IA está bloqueada este mes porque una llamada costó más de lo reservado: el texto salió de una plantilla local.',
  no_disponible: 'La IA no respondió: el texto salió de una plantilla local. Puede reintentar más tarde.',
  respuesta_invalida: 'La IA devolvió algo que no cumple las reglas (cifras o marcadores): se usó una plantilla local.',
};

interface Props<R extends { ia_estado?: IaEstadoGen | null }> {
  /** Ruta base de la API sin prefijo, p. ej. `/resumenes/2026-10`. */
  base: string;
  nombre: string;
  onGenerado: (r: R) => void;
}

/**
 * Generar sin IA (plantilla local) o con IA: la previa muestra la entrada EXACTA que saldría y su
 * huella; nada se envía sin marcar la casilla de aprobación, que empieza desmarcada.
 */
export function Generador<R extends { ia_estado?: IaEstadoGen | null }>({ base, nombre, onGenerado }: Props<R>) {
  const acciones = useAcciones();
  const [previa, setPrevia] = useState<PreviaIA | null>(null);
  const [aprobado, setAprobado] = useState(false);
  const [aviso, setAviso] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const foco = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (aviso) foco.current?.focus();
  }, [aviso]);

  async function generar(usarIa: boolean) {
    await acciones.ejecutar('generar', async () => {
      setError(null);
      try {
        const r = await enviar<R>('POST', `${base}/generar`, {
          usar_ia: usarIa, aprobadas: usarIa && previa ? previa.solicitudes.map((s) => s.huella) : [],
        });
        setPrevia(null);
        setAprobado(false);
        setAviso(r.ia_estado ? RESULTADOS_IA[r.ia_estado] : `${nombre} generado con la plantilla local.`);
        onGenerado(r);
      } catch (e) {
        setError(mensajeError(e));
      }
    });
  }

  async function revisar() {
    await acciones.ejecutar('previa', async () => {
      setError(null);
      setAviso(null);
      setAprobado(false);
      try {
        setPrevia(await enviar<PreviaIA>('POST', `${base}/previa`));
      } catch (e) {
        setPrevia(null);
        setError(`${mensajeError(e)} No se envió nada.`);
      }
    });
  }

  const puede = previa !== null && previa.ia_estado === null && previa.solicitudes.length > 0;
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-2">
        <Boton variante="tinta" disabled={acciones.ocupada('generar')} onClick={() => void generar(false)}>{`Generar ${nombre} sin IA`}</Boton>
        <Boton disabled={acciones.ocupada('previa') || acciones.ocupada('generar')} onClick={() => void revisar()}>{`Revisar envío a la IA (${nombre})`}</Boton>
      </div>
      <div ref={foco} tabIndex={-1} role="status" className="grid gap-1 outline-none">
        {aviso ? <p className="m-0 text-[15px] font-semibold">{aviso}</p> : null}
      </div>
      {error ? <p role="alert" className="m-0 text-[15px] font-semibold">{error}</p> : null}
      {previa ? (
        <section aria-label={`Previa del envío a la IA: ${nombre}`} className="cb-well grid gap-3 rounded-2xl p-4">
          {previa.ia_estado ? (
            <p className="m-0 text-[15px]">
              {previa.ia_estado === 'tope_agotado' ? MOTIVOS.tope_agotado : previa.ia_motivo ? (MOTIVOS[previa.ia_motivo] ?? previa.ia_motivo) : 'La IA no está disponible.'}
              {' '}Puede generar con la plantilla local.
            </p>
          ) : previa.solicitudes.length === 0 ? (
            <p className="m-0 text-[15px]">No hay nada que enviar a la IA: todo está redactado con ella o no hay datos.</p>
          ) : (
            <>
              {previa.aviso_80 ? <p role="status" className="m-0 text-[15px] font-semibold">{`Ya usó el ${previa.porcentaje_usado} % del tope mensual de la IA.`}</p> : null}
              <p className="cb-muted m-0 text-[15px]">
                Esto es exactamente lo que saldría hacia la IA, y nada más. No lleva importes, fechas, cuentas ni nombres: solo hechos como «sube» o «baja» y los nombres de los marcadores que el programa
                sustituirá luego con las cifras exactas. Sin su aprobación no se envía nada.
              </p>
              {previa.solicitudes.map((s, i) => (
                <div key={s.huella} className="grid gap-1">
                  <h4 className="m-0 text-[15px] font-bold">{`Envío ${i + 1} de ${previa.solicitudes.length}`}</h4>
                  <pre data-testid="previa-entrada" tabIndex={0} aria-label={`Entrada exacta del envío ${i + 1}`} className="m-0 max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-xl p-3 text-sm">{JSON.stringify(s.entrada, null, 2)}</pre>
                  <details>
                    <summary className="cursor-pointer text-sm">Instrucciones fijas que la acompañan</summary>
                    <p className="cb-muted m-0 mt-1 whitespace-pre-wrap text-sm">{s.sistema}</p>
                  </details>
                </div>
              ))}
              <Casilla checked={aprobado} onChange={(e) => setAprobado(e.target.checked)}>Apruebo enviar exactamente esto a la IA</Casilla>
              <div>
                <Boton variante="tinta" disabled={!aprobado || !puede || acciones.ocupada('generar')} onClick={() => void generar(true)}>{`Enviar y generar ${nombre} con IA`}</Boton>
              </div>
            </>
          )}
        </section>
      ) : null}
    </div>
  );
}
