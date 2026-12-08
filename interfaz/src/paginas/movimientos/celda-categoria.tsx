import { Boton } from '@/components/ui/boton';
import { Etiqueta } from '@/components/ui/etiqueta';
import { formatearFraccionComoPorcentaje } from '@/lib/formato';
import type { Categoria, Transaccion } from '@/lib/tipos-api';

const ORIGENES: Record<string, string> = { manual: 'Manual', regla: 'Regla', ia: 'IA' };
const pct = (f: string) => formatearFraccionComoPorcentaje(f);

interface Props {
  t: Transaccion;
  categorias: Categoria[];
  /** Categoría que se ve (la elegida aún sin confirmar o la del servidor). */
  valor: string;
  ocupado: boolean;
  onCambiar: (t: Transaccion, categoriaId: string) => void;
  onAceptar: (t: Transaccion) => void;
}

/** Categoría editable en línea, con su origen y confianza o la sugerencia pendiente de aceptar. */
export function CeldaCategoria({ t, categorias, valor, ocupado, onCambiar, onAceptar }: Props) {
  const transferencia = t.tipo === 'transferencia';
  const opciones = transferencia ? [] : categorias.filter((c) => c.naturaleza === t.tipo && (c.activa || c.id === t.categoria_id));
  const sugerida = !t.categoria_id && t.categoria_sugerida_id ? categorias.find((c) => c.id === t.categoria_sugerida_id) : undefined;
  const origen = t.categoria_id ? ORIGENES[t.origen_categoria] : undefined;
  return (
    <div className="grid gap-1.5">
      <select
        className="cb-input"
        aria-label={`Categoría de «${t.descripcion}»`}
        data-cat={t.id}
        value={transferencia ? '' : valor}
        disabled={transferencia || ocupado}
        aria-busy={ocupado || undefined}
        onChange={(e) => onCambiar(t, e.target.value)}
      >
        <option value="">{transferencia ? 'No aplica' : 'Sin categoría'}</option>
        {opciones.map((c) => <option key={c.id} value={c.id}>{c.nombre}</option>)}
      </select>
      {origen ? (
        <Etiqueta>{t.origen_categoria === 'manual' || !t.confianza ? origen : `${origen} · confianza ${pct(t.confianza)}`}</Etiqueta>
      ) : null}
      {!t.categoria_id && t.categoria_sugerida_id ? (
        <div className="flex flex-wrap items-center gap-2">
          <Etiqueta tono="aviso">
            {`Sugerida: ${sugerida?.nombre ?? '(categoría desconocida)'}${t.confianza_sugerida ? ` · confianza ${pct(t.confianza_sugerida)}` : ''}`}
          </Etiqueta>
          <Boton pequeno disabled={ocupado} aria-label={`Aceptar la sugerencia ${sugerida?.nombre ?? ''} para «${t.descripcion}»`} onClick={() => onAceptar(t)}>
            Aceptar sugerencia
          </Boton>
        </div>
      ) : null}
    </div>
  );
}
