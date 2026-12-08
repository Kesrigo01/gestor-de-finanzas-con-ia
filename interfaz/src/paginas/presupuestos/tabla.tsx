import { useState, type KeyboardEvent } from 'react';
import { enviar } from '@/api/cliente';
import type { components } from '@/api/esquema.gen';
import { mensajeError } from '@/api/errores';
import { Celda, CeldaTitulo, Fila, Tabla } from '@/components/marco/tabla';
import { Boton } from '@/components/ui/boton';
import { useToast } from '@/components/ui/toast';
import { formatearMes } from '@/lib/formato';

type Categoria = components['schemas']['CategoriaOut'];

/** Importe positivo con punto decimal, hasta 16 dígitos enteros y 2 decimales. */
const IMPORTE = /^\d{1,16}(\.\d{1,2})?$/;
const TEXTO_IMPORTE = 'Escriba un importe positivo con punto decimal (0 si no quiere tope).';

export function TablaPresupuestos({ mes, categorias, importes }: { mes: string; categorias: readonly Categoria[]; importes: ReadonlyMap<string, string> }) {
  return (
    <Tabla titulo="Presupuesto por categoría de gasto" columnas={[{ titulo: 'Categoría' }, { titulo: 'Presupuesto del mes (COP)' }, { titulo: 'Acciones' }]}>
      {categorias.map((c) => <FilaPresupuesto key={`${mes}:${c.id}`} mes={mes} categoria={c} inicial={importes.get(c.id) ?? ''} />)}
    </Tabla>
  );
}

function FilaPresupuesto({ mes, categoria: c, inicial }: { mes: string; categoria: Categoria; inicial: string }) {
  const { avisar } = useToast();
  const [valor, setValor] = useState(inicial);
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const id = `imp-${c.id}`;

  async function guardar() {
    if (guardando) return;
    const v = valor.trim();
    setError(null);
    if (!IMPORTE.test(v)) {
      setError(TEXTO_IMPORTE);
      document.getElementById(id)?.focus();
      return;
    }
    setGuardando(true);
    try {
      const r = await enviar<{ importe: string }>('PUT', `/presupuestos/${c.id}/${mes}`, { importe: v });
      setValor(r.importe);
      avisar(`Presupuesto de ${c.nombre} guardado.`);
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setGuardando(false);
    }
  }
  const alTeclear = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      void guardar();
    }
  };

  return (
    <Fila>
      <CeldaTitulo>{c.activa ? c.nombre : `${c.nombre} (desactivada)`}</CeldaTitulo>
      <Celda etiqueta="Presupuesto del mes (COP)">
        <div className="grid w-full gap-1 sm:max-w-[260px]">
          <input
            id={id}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            className="cb-input text-right"
            value={valor}
            onChange={(e) => setValor(e.target.value)}
            onKeyDown={alTeclear}
            aria-label={`Presupuesto de ${c.nombre} para ${formatearMes(mes)}`}
            aria-describedby={error ? `${id}-error` : undefined}
            aria-invalid={error ? true : undefined}
          />
          {error ? <p id={`${id}-error`} role="alert" className="text-left text-sm font-semibold text-[var(--cb-down)]">{error}</p> : null}
        </div>
      </Celda>
      <Celda etiqueta="Acciones">
        <Boton pequeno variante="tinta" aria-disabled={guardando} aria-label={`Guardar presupuesto de ${c.nombre}`} onClick={() => void guardar()}>Guardar</Boton>
      </Celda>
    </Fila>
  );
}
