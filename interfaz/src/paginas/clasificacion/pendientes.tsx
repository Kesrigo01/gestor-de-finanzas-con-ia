import { useEffect, useRef, useState } from 'react';
import { enviar, obtener } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Casilla } from '@/components/ui/casilla';
import { EstadoCarga, EstadoError, EstadoVacio } from '@/components/ui/estados';
import { Cabecera, Celda, Cuerpo, Fila, Tabla, Th } from '@/components/ui/tabla';
import { useToast } from '@/components/ui/toast';
import { useVersionPrivacidad, versionPrivacidad } from '@/lib/privacidad-version';
import { plural } from '@/lib/texto';
import type { Consumo, Previa, ResultadoEjecutar } from '@/lib/tipos-api';
import { useAcciones, useMontado } from '@/lib/useAcciones';
import { Link } from 'react-router';
import { MOTIVOS } from './estado-ia';
import { claveTexto, cuerpoConIA, MAX_PENDIENTES, puedeEnviar, recolectar, textoBotonIA, type PreviaLocal } from './previa';

const TIPOS = { gasto: 'Gasto', ingreso: 'Ingreso' } as const;
const RESULTADOS: Record<string, string> = {
  usada: 'La IA clasificó los textos enviados.',
  cache: 'Se usaron respuestas guardadas: no hubo envío ni costo.',
  deshabilitada: 'La IA no se usó: solo actuaron las reglas.',
  tope_agotado: 'Se alcanzó el tope mensual: lo que faltó quedó sin categoría.',
  no_disponible: 'La IA no respondió. Lo pendiente quedó sin categoría; puede reintentar más tarde.',
  respuesta_invalida: 'La IA devolvió una respuesta que no se pudo usar. Lo pendiente quedó sin categoría.',
};

type Preparacion = { tipo: 'nada' } | { tipo: 'cargando' } | { tipo: 'vacio' } | { tipo: 'error'; mensaje: string };

/**
 * Clasificar pendientes. La previa de envío (los textos y categorías que la IA recibiría) vive solo
 * en el estado de este componente: cambiar la reclasificación o las palabras ocultas la invalida, un
 * fallo de la previa o del consumo no deja enviar nada y al desmontar se descarta.
 */
export function Pendientes({ onEjecutada }: { onEjecutada: () => void }) {
  const toast = useToast();
  const acciones = useAcciones();
  const montado = useMontado();
  const generacion = useRef(0); // una respuesta de una previa invalidada se descarta
  const cajaResultado = useRef<HTMLDivElement>(null);
  const [reclasificar, setReclasificar] = useState(false);
  const [prep, setPrep] = useState<Preparacion>({ tipo: 'nada' });
  const [previa, setPrevia] = useState<PreviaLocal | null>(null);
  const [marcadas, setMarcadas] = useState<ReadonlySet<string>>(new Set()); // desmarcadas por defecto
  const [resultado, setResultado] = useState<ResultadoEjecutar | null>(null);
  const version = useVersionPrivacidad();
  const vigente = previa !== null && previa.version === version;

  useEffect(() => {
    if (resultado) cajaResultado.current?.focus();
  }, [resultado]);
  useEffect(() => {
    const gen = generacion;
    return () => {
      gen.current += 1; // al desmontar, lo que esté en vuelo queda obsoleto y la previa se pierde con el estado
    };
  }, []);

  function invalidar() {
    generacion.current += 1;
    setPrevia(null);
    setMarcadas(new Set());
    setResultado(null);
    setPrep({ tipo: 'nada' });
  }

  async function preparar() {
    await acciones.ejecutar('preparar', async () => {
      const gen = ++generacion.current;
      const vigenteAun = () => gen === generacion.current && montado.current;
      setPrevia(null);
      setMarcadas(new Set());
      setResultado(null);
      setPrep({ tipo: 'cargando' });
      try {
        const rec = await recolectar(reclasificar, vigenteAun);
        if (!rec || !vigenteAun()) return;
        if (!rec.ids.length) {
          setPrep({ tipo: 'vacio' });
          return;
        }
        // la versión se toma antes de pedir: si las palabras cambian mientras tanto, la previa nace invalidada
        const v = versionPrivacidad();
        const [p, consumo] = await Promise.all([
          enviar<Previa>('POST', '/clasificacion/previa', { ids: rec.ids, reclasificar }),
          obtener<Consumo>('/ia/consumo'), // si falla, no hay previa y no se envía nada
        ]);
        if (!vigenteAun()) return;
        setPrevia({
          ids: rec.ids, reclasificar, items: p.items, categorias: p.categorias.map((c) => ({ nombre: c.nombre, naturaleza: c.naturaleza })),
          categorias_omitidas: p.categorias_omitidas, resueltos_sin_ia: p.resueltos_sin_ia, sin_envio: p.sin_envio, ia_estado: p.ia_estado,
          consumo, truncado: rec.truncado, version: v,
        });
        setPrep({ tipo: 'nada' });
      } catch (e) {
        if (vigenteAun()) setPrep({ tipo: 'error', mensaje: mensajeError(e) });
      }
    });
  }

  async function ejecutar(usarIa: boolean) {
    const p = previa;
    if (!p || !vigente) return;
    const marcados = cuerpoConIA(p, marcadas);
    if (usarIa && (!puedeEnviar(p) || marcados.textos.length === 0)) return; // nada sale sin lista explícita
    await acciones.ejecutar('ejecutar', async () => {
      const gen = generacion.current;
      try {
        const r = await enviar<ResultadoEjecutar>('POST', '/clasificacion/ejecutar', {
          ids: p.ids, usar_ia: usarIa, reclasificar: p.reclasificar, ...(usarIa ? marcados : {}),
        });
        if (gen !== generacion.current || !montado.current) return;
        setPrevia(null); // la previa se gastó: otra acción exige otra previa
        setMarcadas(new Set());
        setResultado(r);
        onEjecutada();
      } catch (e) {
        toast.fallar(mensajeError(e));
      }
    });
  }

  const mostrar = vigente ? previa : null;
  const envio = mostrar !== null && puedeEnviar(mostrar);
  const nMarcados = mostrar ? cuerpoConIA(mostrar, marcadas).textos.length : 0;
  const ocupado = acciones.ocupada('ejecutar');
  return (
    <div className="grid gap-4">
      <p className="cb-muted m-0 text-[15px]">
        Primero actúan sus reglas y las respuestas guardadas. Solo lo que quede sin resolver puede enviarse a la IA, y únicamente después de que usted vea y confirme los textos.
      </p>
      <Casilla checked={reclasificar} onChange={(e) => { setReclasificar(e.target.checked); invalidar(); }}>
        También volver a clasificar los que una regla o la IA ya clasificaron (los que usted eligió nunca cambian)
      </Casilla>
      <div>
        <Boton id="preparar-clasificacion" variante="tinta" disabled={acciones.ocupada('preparar') || ocupado} aria-busy={acciones.ocupada('preparar') || undefined} onClick={() => void preparar()}>
          Preparar clasificación
        </Boton>
      </div>

      <div aria-live="polite">
        {prep.tipo === 'cargando' ? <EstadoCarga etiqueta="Revisando movimientos…" alto={80} /> : null}
        {prep.tipo === 'vacio' ? <EstadoVacio titulo="No hay nada por clasificar" texto="Todos los movimientos tienen categoría, o son transferencias." /> : null}
        {prep.tipo === 'error' ? <EstadoError mensaje={`${prep.mensaje} No se envió nada.`} onReintentar={() => void preparar()} /> : null}
        {previa && !vigente ? <p role="status" className="m-0 text-[15px] font-semibold">Las palabras ocultas cambiaron: la previa ya no vale. Prepare la clasificación de nuevo.</p> : null}
      </div>

      {mostrar ? (
        <section aria-label="Previa de la clasificación" className="grid gap-3.5">
          {mostrar.truncado ? <p role="status" className="m-0 text-[15px]">{`Se revisan solo los primeros ${MAX_PENDIENTES} movimientos. Cuando termine, vuelva a preparar para seguir con el resto.`}</p> : null}
          <h3 className="m-0 text-base font-bold">Qué pasará</h3>
          <dl data-testid="cla-conteos" className="m-0 grid grid-cols-[repeat(auto-fit,minmax(10rem,1fr))] gap-3">
            {([
              ['Movimientos revisados', mostrar.ids.length], ['Los resuelven reglas o respuestas guardadas', mostrar.resueltos_sin_ia],
              ['Textos que se enviarían', mostrar.items.length], ['Sin envío posible', mostrar.sin_envio],
            ] as Array<[string, number]>).map(([t, v]) => (
              <div key={t} className="cb-well rounded-2xl px-3.5 py-2.5">
                <dt className="cb-muted text-sm">{t}</dt>
                <dd className="m-0 text-xl font-bold tabular-nums">{v}</dd>
              </div>
            ))}
          </dl>

          {envio ? (
            <section aria-labelledby="cla-envio-t" className="grid gap-3">
              <h3 id="cla-envio-t" className="m-0 text-base font-bold">Textos que saldrían de su equipo hacia la IA</h3>
              <p className="cb-muted m-0 text-[15px]">
                Ningún texto viene marcado: marque los que acepta enviar. Esto es todo lo que se enviaría, nada más: los textos de abajo y los nombres de categoría de la lista siguiente, sin importes,
                fechas, cuentas ni palabras que usted ocultó. Si un texto aún contiene algo personal, desmárquelo y no se enviará. Puede ocultar palabras en <Link to="/ajustes" className="underline">Ajustes</Link>.
                Al marcar al menos un texto aprueba también la lista de categorías.
              </p>
              <h4 className="m-0 text-[15px] font-bold">Nombres de categoría que acompañan a los textos</h4>
              <p data-testid="cla-categorias" className="m-0 text-[15px]">{mostrar.categorias.map((c) => `${c.nombre} (${TIPOS[c.naturaleza].toLowerCase()})`).join(', ')}</p>
              {mostrar.categorias_omitidas ? (
                <p className="cb-muted m-0 text-sm">{plural(mostrar.categorias_omitidas, 'categoría no se envía', 'categorías no se envían')} porque su nombre contiene una palabra oculta, un correo, una dirección web o un número largo.</p>
              ) : null}
              <div className="flex flex-wrap gap-2">
                <Boton pequeno onClick={() => setMarcadas(new Set(mostrar.items.map(claveTexto)))}>Marcar todos</Boton>
                <Boton pequeno onClick={() => setMarcadas(new Set())}>Desmarcar todos</Boton>
              </div>
              <Tabla titulo="Textos que se enviarían a la IA">
                <Cabecera><Th>Enviar</Th><Th>Texto</Th><Th>Tipo</Th><Th num>Movimientos</Th></Cabecera>
                <Cuerpo>
                  {mostrar.items.map((i) => {
                    const k = claveTexto(i);
                    return (
                      <Fila key={k}>
                        <Celda etiqueta="Enviar">
                          <Casilla
                            aria-label={`Enviar «${i.texto}» (${TIPOS[i.naturaleza].toLowerCase()})`}
                            checked={marcadas.has(k)}
                            onChange={(e) => setMarcadas((s) => { const x = new Set(s); if (e.target.checked) x.add(k); else x.delete(k); return x; })}
                          >{''}</Casilla>
                        </Celda>
                        <Celda etiqueta="Texto">{i.texto}</Celda>
                        <Celda etiqueta="Tipo">{TIPOS[i.naturaleza]}</Celda>
                        <Celda etiqueta="Movimientos" num>{i.movimientos}</Celda>
                      </Fila>
                    );
                  })}
                </Cuerpo>
              </Tabla>
            </section>
          ) : mostrar.ia_estado ? (
            <p role="status" className="m-0 text-[15px] font-semibold">
              {mostrar.ia_estado === 'deshabilitada' ? (mostrar.consumo.motivo && MOTIVOS[mostrar.consumo.motivo]) || RESULTADOS.deshabilitada : MOTIVOS.tope_agotado}
            </p>
          ) : mostrar.items.length === 0 ? (
            <p className="cb-muted m-0 text-[15px]">No queda nada por enviar a la IA.</p>
          ) : (
            <p role="status" className="m-0 text-[15px] font-semibold">El envío a la IA no está disponible ahora: solo pueden actuar las reglas.</p>
          )}

          <div className="flex flex-wrap gap-2">
            <Boton disabled={ocupado} aria-busy={ocupado || undefined} onClick={() => void ejecutar(false)}>Clasificar solo con reglas</Boton>
            {envio ? (
              <Boton variante="tinta" disabled={ocupado || nMarcados === 0} aria-busy={ocupado || undefined} onClick={() => void ejecutar(true)}>{textoBotonIA(nMarcados)}</Boton>
            ) : null}
          </div>
        </section>
      ) : null}

      {resultado ? (
        <div ref={cajaResultado} tabIndex={-1} role="status" data-testid="cla-resultado" className="cb-well grid gap-2 rounded-2xl p-4 outline-none">
          <h3 className="m-0 text-base font-bold">Resultado</h3>
          <dl className="m-0 grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-3">
            {([
              ['Revisados', resultado.procesados], ['Por reglas', resultado.por_regla], ['Por respuestas guardadas', resultado.por_cache], ['Por la IA', resultado.por_ia],
              ['Sugeridos', resultado.sugeridas], ['Sin categoría', resultado.sin_categoria], ['Textos omitidos', resultado.textos_omitidos],
            ] as Array<[string, number]>).map(([t, v]) => (
              <div key={t}>
                <dt className="cb-muted text-sm">{t}</dt>
                <dd className="m-0 text-lg font-bold tabular-nums">{v}</dd>
              </div>
            ))}
          </dl>
          <p className="m-0 text-[15px]">{(resultado.ia_estado && RESULTADOS[resultado.ia_estado]) || 'No hizo falta consultar a la IA.'}</p>
          {resultado.textos_omitidos ? (
            <p className="m-0 text-[15px]">{`${plural(resultado.textos_omitidos, 'texto no se envió', 'textos no se enviaron')} porque no estaban aprobados o dejaron de coincidir con lo que usted vio.`}</p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
