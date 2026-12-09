import { useEffect } from 'react';
import { useSearchParams } from 'react-router';
import { EnTitulo } from '@/components/marco/en-titulo';
import { SelectorMes } from '@/components/marco/selector-mes';
import { Entrada } from '@/components/ui/entrada';
import { formatearMes } from '@/lib/formato';
import { mesDeParametro } from '@/lib/resumen-mes';
import { ListaConsejos } from './lista-consejos';
import { ResumenMensual } from './resumen-mensual';

/** Resumen del mes y consejos de ahorro. El mes vive en la URL; las cifras salen del servidor. */
export default function Consejos() {
  const [params, setParams] = useSearchParams();
  const { mes } = mesDeParametro(params.get('mes'));
  const actual = params.get('mes');
  useEffect(() => {
    if (actual !== mes) setParams({ mes }, { replace: true });
  }, [actual, mes, setParams]);
  return (
    <div className="grid gap-4">
      <EnTitulo><SelectorMes mes={mes} onCambio={(m) => setParams({ mes: m })} navegacion /></EnTitulo>
      <Entrada className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Resumen del mes">
        <h2 className="m-0 text-lg font-bold">{`Resumen de ${formatearMes(mes)}`}</h2>
        <ResumenMensual key={mes} mes={mes} />
      </Entrada>
      <Entrada i={1} className="cb-pane grid gap-3 p-5 max-sm:p-4" etiqueta="Consejos de ahorro">
        <h2 className="m-0 text-lg font-bold">Consejos de ahorro</h2>
        <p className="cb-muted m-0 text-[15px]">Las reglas detectan; cada consejo muestra los datos que lo sustentan. La IA está apagada por defecto y nunca recibe importes.</p>
        <ListaConsejos key={mes} mes={mes} />
      </Entrada>
    </div>
  );
}
