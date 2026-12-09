import { useEffect, useState } from 'react';
import { enviar, obtener } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { EstadoCarga, EstadoError } from '@/components/ui/estados';
import { useToast } from '@/components/ui/toast';
import { formatearMes } from '@/lib/formato';
import { desescapar } from '@/lib/texto';
import type { Consejo, ConsejosMes } from '@/lib/tipos-api';
import { useAcciones } from '@/lib/useAcciones';
import { Evidencia } from './evidencia';
import { Generador } from './generador';

const REGLAS: Record<Consejo['regla'], string> = {
  exceso_categoria: 'Gasto por encima de lo habitual',
  presupuesto_superado: 'Presupuesto superado',
  suscripcion: 'Cargo recurrente',
  subida_recurrente: 'Subida de un cargo recurrente',
};
const ESTADOS = { activo: 'Activo', descartado: 'Descartado', obsoleto: 'Ya no aplica' } as const;
const AVISO: Record<ConsejosMes['estado'], string> = {
  no_disponible: 'Los consejos se generan solo para meses completos. Este mes aún no termina.',
  sin_generar: 'Hay consejos por generar para este mes.',
  vigente: '',
  desactualizado: 'Los movimientos cambiaron: los consejos guardados ya no coinciden con lo que detectan las reglas. Vuelva a generarlos.',
};

export function ListaConsejos({ mes }: { mes: string }) {
  const toast = useToast();
  const acciones = useAcciones();
  const [r, setR] = useState<{ mes: string; datos?: ConsejosMes; error?: unknown } | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let vivo = true;
    obtener<ConsejosMes>('/consejos', { mes }).then(
      (datos) => { if (vivo) setR({ mes, datos }); },
      (error: unknown) => { if (vivo) setR({ mes, error }); },
    );
    return () => { vivo = false; };
  }, [mes, version]);

  if (!r || r.mes !== mes) return <EstadoCarga alto={120} />;
  if (r.error || !r.datos) return <EstadoError mensaje={mensajeError(r.error)} onReintentar={() => setVersion((v) => v + 1)} />;
  const x = r.datos;

  async function cambiar(c: Consejo, estado: 'activo' | 'descartado') {
    await acciones.ejecutar(c.id, async () => {
      try {
        const n = await enviar<Consejo>('PATCH', `/consejos/${c.id}`, { estado });
        setR((a) => (a?.datos ? { ...a, datos: { ...a.datos, items: a.datos.items.map((i) => (i.id === n.id ? n : i)) } } : a));
      } catch (e) {
        toast.fallar(mensajeError(e));
      }
    });
  }

  const visibles = x.items.filter((c) => c.estado !== 'obsoleto');
  const obsoletos = x.items.length - visibles.length;
  return (
    <div className="grid gap-3">
      {AVISO[x.estado] ? <p role="status" className="m-0 text-[15px] font-semibold">{AVISO[x.estado]}</p> : null}
      {x.completo && x.estado === 'vigente' && x.items.length === 0 ? <p className="m-0 text-[15px]">{`Las reglas no detectaron nada que aconsejar en ${formatearMes(mes)}.`}</p> : null}
      {x.completo ? <Generador<ConsejosMes> base={`/consejos/${mes}`} nombre="consejos" onGenerado={(n) => setR({ mes, datos: n })} /> : null}
      <ul aria-label="Consejos del mes" className="m-0 grid list-none gap-3 p-0">
        {visibles.map((c) => (
          <li key={c.id} className="cb-well grid gap-2 rounded-2xl p-4">
            <h3 className="m-0 text-base font-bold">{REGLAS[c.regla]}{c.evidencia.categoria_nombre ? `: ${c.evidencia.categoria_nombre}` : c.evidencia.comercio ? `: ${c.evidencia.comercio}` : ''}</h3>
            <p className="m-0 text-[15px]">{desescapar(c.texto)}</p>
            <p className="cb-muted m-0 text-sm">{`${ESTADOS[c.estado]} · ${c.origen === 'ia' ? 'Redactado con IA' : 'Plantilla local'}`}</p>
            <Evidencia e={c.evidencia} />
            <div>
              {c.estado === 'activo'
                ? <Boton pequeno disabled={acciones.ocupada(c.id)} aria-label={`Descartar el consejo «${REGLAS[c.regla]}»`} onClick={() => void cambiar(c, 'descartado')}>Descartar</Boton>
                : <Boton pequeno disabled={acciones.ocupada(c.id)} aria-label={`Restaurar el consejo «${REGLAS[c.regla]}»`} onClick={() => void cambiar(c, 'activo')}>Restaurar</Boton>}
            </div>
          </li>
        ))}
      </ul>
      {obsoletos ? <p className="cb-muted m-0 text-sm">{`${obsoletos} consejo(s) anteriores ya no aplican y no se muestran.`}</p> : null}
    </div>
  );
}
