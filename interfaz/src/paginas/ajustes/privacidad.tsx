import { useEffect, useRef, useState, type FormEvent } from 'react';
import { enviar } from '@/api/cliente';
import { mensajeError } from '@/api/errores';
import { Boton } from '@/components/ui/boton';
import { Campo } from '@/components/ui/campo';
import { useToast } from '@/components/ui/toast';
import { notificarPrivacidadCambiada } from '@/lib/privacidad-version';
import { useAcciones } from '@/lib/useAcciones';

export const MAX_PALABRAS = 100;

/** Líneas no vacías del borrador, recortadas. */
export const lineasDe = (texto: string): string[] => texto.split('\n').map((x) => x.trim()).filter(Boolean);

/** Mensaje de error del borrador, o null si se puede guardar. */
export function validarPalabras(lineas: string[]): string | null {
  const mala = lineas.find((x) => x.length < 2 || x.length > 60);
  if (mala !== undefined) return `«${mala.slice(0, 20)}»: cada línea debe tener de 2 a 60 caracteres.`;
  if (lineas.length > MAX_PALABRAS) return `Máximo ${MAX_PALABRAS} líneas.`;
  return null;
}

/** Palabras ocultas: el borrador se guarda con un botón y avisa si hay cambios sin guardar. */
export function Privacidad({ inicial }: { inicial: string[] }) {
  const toast = useToast();
  const acciones = useAcciones();
  const campo = useRef<HTMLFormElement>(null);
  const [base, setBase] = useState(inicial.join('\n'));
  const [borrador, setBorrador] = useState(base);
  const [error, setError] = useState<string | undefined>();
  const [intento, setIntento] = useState(0);
  const sucio = borrador !== base;

  useEffect(() => {
    if (intento > 0) campo.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus();
  }, [intento]);
  useEffect(() => {
    if (!sucio) return;
    const avisar = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', avisar);
    return () => window.removeEventListener('beforeunload', avisar);
  }, [sucio]);

  async function guardar(ev?: FormEvent) {
    ev?.preventDefault();
    const lineas = lineasDe(borrador);
    const falla = validarPalabras(lineas);
    setError(falla ?? undefined);
    if (falla) {
      setIntento((n) => n + 1);
      return;
    }
    await acciones.ejecutar('guardar', async () => {
      try {
        const r = await enviar<{ palabras_ocultar: string[] }>('PUT', '/ajustes/privacidad', { palabras_ocultar: lineas });
        const texto = r.palabras_ocultar.join('\n');
        setBase(texto);
        setBorrador(texto);
        notificarPrivacidadCambiada(); // cualquier previa de envío hecha antes deja de valer
        toast.avisar('Guardado. Se aplica a los próximos envíos.');
      } catch (e) {
        setError(mensajeError(e));
        setIntento((n) => n + 1);
      }
    });
  }

  const ocupado = acciones.ocupada('guardar');
  return (
    <form ref={campo} onSubmit={(ev) => void guardar(ev)} noValidate className="grid gap-3">
      <p className="cb-muted m-0 text-[15px]">
        Estas palabras (nombres, apellidos, apodos, lo que usted quiera proteger) nunca salen hacia la IA: se borran de los textos antes de enviarlos, también si aparecen con puntos, espacios, tildes o
        mayúsculas distintas («P.E.D.R.O»). Una categoría cuyo nombre contenga una de ellas tampoco se envía. No se detectan iniciales como «J. Pérez»: revise siempre la previa de envío.
      </p>
      <Campo etiqueta="Palabras o frases a ocultar (una por línea)" pista="Hasta 100 líneas, de 2 a 60 caracteres cada una. Las repetidas se unen." error={error}>
        <textarea className="cb-input py-2.5" rows={8} value={borrador} onChange={(e) => setBorrador(e.target.value)} />
      </Campo>
      {sucio ? (
        <div role="status" className="cb-well flex flex-wrap items-center gap-3 rounded-2xl px-3.5 py-2">
          <span className="text-[15px] font-semibold">Hay cambios sin guardar.</span>
          <Boton pequeno onClick={() => { setBorrador(base); setError(undefined); }}>Descartar cambios</Boton>
        </div>
      ) : null}
      <div>
        <Boton type="submit" variante="tinta" disabled={ocupado} aria-busy={ocupado || undefined}>Guardar</Boton>
      </div>
    </form>
  );
}
