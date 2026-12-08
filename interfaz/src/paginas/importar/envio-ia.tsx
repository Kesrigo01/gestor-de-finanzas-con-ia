import { Boton } from '@/components/ui/boton';
import { Casilla } from '@/components/ui/casilla';
import { Cabecera, Celda, Cuerpo, Fila, Tabla, Th } from '@/components/ui/tabla';
import { plural } from '@/lib/texto';
import type { CategoriasEnvio } from '@/lib/tipos-api';
import { Link } from 'react-router';
import type { FilaIA } from './aprobacion';

interface Props {
  filas: FilaIA[];
  categorias: CategoriasEnvio;
  marcadas: ReadonlySet<number>;
  aprobados: number;
  onMarcar: (numero: number, marcada: boolean) => void;
  onTodas: (marcada: boolean) => void;
}

/**
 * Lo que saldría hacia la IA: el texto saneado de cada fila y los nombres de categoría, tal como
 * los devolvió el servidor. Las casillas empiezan desmarcadas; sin marca, no se envía nada.
 */
export function EnvioIA({ filas, categorias, marcadas, aprobados, onMarcar, onTodas }: Props) {
  const n = marcadas.size;
  return (
    <section aria-labelledby="envio-ia-t" className="grid gap-3">
      <h3 id="envio-ia-t" className="m-0 text-base font-bold">Textos que se enviarían a la IA</h3>
      <p className="cb-muted m-0 text-[15px]">
        La IA está habilitada. Después de importar, lo que no resuelvan sus reglas ni las respuestas guardadas se enviaría a Anthropic. Se envía todo lo que ve aquí y nada más: estos
        textos y los nombres de categoría de la lista siguiente, sin importes, fechas, cuentas ni palabras que usted ocultó (puede ocultar palabras en <Link to="/ajustes" className="underline">Ajustes</Link>). Si algún
        texto aún contiene algo personal, quítele la marca y no se enviará. Sin su aprobación en esta pantalla no se envía nada. Al marcar al menos un texto aprueba también la lista de categorías.
      </p>
      <h4 className="m-0 text-[15px] font-bold">Nombres de categoría que acompañan a los textos</h4>
      <p data-testid="ia-categorias" className="m-0 text-[15px]">{categorias.categorias.map((c) => `${c.nombre} (${c.naturaleza})`).join(', ')}</p>
      {categorias.categorias_omitidas ? (
        <p className="cb-muted m-0 text-sm">
          {plural(categorias.categorias_omitidas, 'categoría no se envía', 'categorías no se envían')} porque su nombre contiene una palabra oculta, un correo, una dirección web o un número largo.
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Boton pequeno onClick={() => onTodas(true)}>Marcar todos</Boton>
        <Boton pequeno onClick={() => onTodas(false)}>Desmarcar todos</Boton>
      </div>
      <Tabla titulo="Textos que se enviarían a la IA, uno por fila de la previa">
        <Cabecera><Th>Enviar</Th><Th>Fila</Th><Th>Texto que se enviaría</Th></Cabecera>
        <Cuerpo>
          {filas.map((f) => (
            <Fila key={f.numero}>
              <Celda etiqueta="Enviar">
                <Casilla aria-label={`Enviar el texto de la fila ${f.numero}`} checked={marcadas.has(f.numero)} onChange={(e) => onMarcar(f.numero, e.target.checked)}>{''}</Casilla>
              </Celda>
              <Celda etiqueta="Fila">{f.numero}</Celda>
              <Celda etiqueta="Texto">{f.texto}</Celda>
            </Fila>
          ))}
        </Cuerpo>
      </Tabla>
      <p role="status" data-testid="ia-resumen" className="cb-muted m-0 text-sm">
        {`${plural(n, 'texto marcado', 'textos marcados')} de ${filas.length}. ${n ? (aprobados === n ? '' : `Se enviarían ${plural(aprobados, 'texto distinto', 'textos distintos')}: un texto repetido solo sale si todas sus filas están marcadas.`) : 'Si no marca ninguno, no se envía nada a la IA.'}`}
      </p>
    </section>
  );
}
