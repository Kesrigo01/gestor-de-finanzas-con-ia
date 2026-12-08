import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import { Boton } from '@/components/ui/boton';
import { mesValido, puedeMover, sumarMeses, TEXTO_MES_INVALIDO } from '@/lib/resumen-mes';

interface Props {
  mes: string;
  onCambio: (mes: string) => void;
  /** Botones «Mes anterior» y «Mes siguiente». */
  navegacion?: boolean;
}

const AYUDA = 'Formato AAAA-MM, por ejemplo 2026-03.';

/**
 * Selector de mes en una sola fila: AAAA-MM validado antes de tocar la URL o la API. El campo no
 * es controlado para no pisar lo que se teclea. La ayuda de formato solo se ve si el navegador
 * trata el mes como texto o hay error; siempre sigue asociada con aria-describedby.
 */
export function SelectorMes({ mes, onCambio, navegacion = false }: Props) {
  const ref = useRef<HTMLInputElement>(null);
  const idAyuda = useId();
  const idError = useId();
  // el aviso pertenece al mes en que se produjo: si el mes cambia (botones, URL), deja de aplicar
  const [fallo, setFallo] = useState<string | null>(null);
  const [comoTexto, setComoTexto] = useState(false);
  const error = fallo === mes ? TEXTO_MES_INVALIDO : null;

  useEffect(() => {
    if (ref.current && ref.current.value !== mes) ref.current.value = mes;
  }, [mes]);
  useEffect(() => {
    // sin selector nativo de mes el campo vuelve a ser de texto
    const t = window.setTimeout(() => setComoTexto(ref.current?.type !== 'month'), 0);
    return () => window.clearTimeout(t);
  }, []);

  const alCambiar = (valor: string) => {
    if (!mesValido(valor)) {
      setFallo(mes);
      return;
    }
    setFallo(null);
    if (valor !== mes) onCambio(valor);
  };

  const flecha = 'max-sm:w-11 max-sm:px-0';
  return (
    <div role="group" aria-label="Mes" className="grid gap-1">
      <div className="flex items-center gap-2 max-sm:justify-between">
        {navegacion ? (
          <Boton className={flecha} disabled={!puedeMover(mes, -1)} onClick={() => onCambio(sumarMeses(mes, -1))}>
            <ChevronLeft size={16} aria-hidden="true" /><span className="max-sm:sr-only">Mes anterior</span>
          </Boton>
        ) : null}
        <label className="min-w-0 flex-1 sm:flex-none">
          <span className="sr-only">Mes (AAAA-MM)</span>
          <input
            ref={ref}
            type="month"
            className="cb-input sm:w-[190px]"
            min="2000-01"
            max="2100-12"
            defaultValue={mes}
            placeholder="AAAA-MM"
            onChange={(e) => alCambiar(e.target.value)}
            aria-describedby={`${idAyuda}${error ? ` ${idError}` : ''}`}
            aria-invalid={error ? true : undefined}
          />
        </label>
        {navegacion ? (
          <Boton className={flecha} disabled={!puedeMover(mes, 1)} onClick={() => onCambio(sumarMeses(mes, 1))}>
            <span className="max-sm:sr-only">Mes siguiente</span><ChevronRight size={16} aria-hidden="true" />
          </Boton>
        ) : null}
      </div>
      <p id={idAyuda} className={comoTexto || error ? 'cb-faint text-sm' : 'sr-only'}>{AYUDA}</p>
      {error ? <p id={idError} role="alert" className="text-sm font-semibold text-[var(--cb-down)]">{error}</p> : null}
    </div>
  );
}
