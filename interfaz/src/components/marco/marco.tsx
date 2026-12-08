/**
 * Derivado de «Corbel — Sales Analytics Dashboard», de Code and Chill
 * (https://21st.dev/@codeandchill/components/corbel-sales-dashboard).
 * Licencia declarada en esa página: MIT (consulta 2026-12-03; texto no visto).
 * Adaptado: rutas con react-router, sin equipo, notificaciones ni contador en vivo.
 */
import { m } from 'motion/react';
import { Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { Link, Outlet, useLocation } from 'react-router';
import { EstadoCarga } from '@/components/ui/estados';
import { EXPO, useT } from '@/lib/movimiento';
import { BotonMas, Dock } from './dock';
import { HojaMas } from './hoja-mas';
import { LimiteError } from './limite-error';
import { ChevronMas, MenuMas } from './menu-mas';
import { MAS, PAGINAS, PESTANAS, paginaDe } from './navegacion';
import { Titulo } from './titulo';
import type { ContextoMarco } from './en-titulo';
import { Pildora, type ItemPildora } from '@/components/ui/pildora';

function Logo({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <path d="M4.5 3.5h15v4.2h-4.6v4.4h-4.4v4.4H6.6v4h-2.1z" fill="currentColor" />
    </svg>
  );
}

export const NOMBRE_APP = 'Gestor de finanzas';

/** Marco de la aplicación: barra superior, dock, título animado y contenido de la ruta. */
export function Marco({ titulo }: { titulo?: string }) {
  const T = useT();
  const { pathname } = useLocation();
  const pagina = paginaDe(pathname);
  const nombre = titulo ?? pagina?.titulo ?? 'Página no encontrada';
  // abiertos solo en la ruta donde se abrieron: al navegar (también atrás/adelante) se cierran
  const [menuEn, setMenuEn] = useState<string | null>(null);
  const [hojaEn, setHojaEn] = useState<string | null>(null);
  const menu = menuEn === pathname;
  const hoja = hojaEn === pathname;
  const disparador = useRef<HTMLElement | null>(null);
  const [ranura, setRanura] = useState<HTMLElement | null>(null);
  const contexto: ContextoMarco = { ranura };
  const cerrarMenu = useCallback(() => setMenuEn(null), [setMenuEn]);
  const cerrarHoja = useCallback(() => setHojaEn(null), [setHojaEn]);

  useEffect(() => {
    document.title = `${nombre} · ${NOMBRE_APP}`;
  }, [nombre]);
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [pathname]);

  const enMas = pagina !== null && (MAS as string[]).includes(pagina.id);
  const valor: string | null = enMas ? 'mas' : pagina && (PESTANAS as string[]).includes(pagina.id) ? pagina.id : null;
  const items: ItemPildora[] = [
    ...PESTANAS.map((id) => ({ id, etiqueta: PAGINAS[id].titulo, href: PAGINAS[id].ruta })),
    {
      id: 'mas',
      etiqueta: 'Más',
      final: <ChevronMas abierto={menu} />,
      actual: false,
      sr: enMas && pagina ? `, mostrando ${pagina.titulo}` : '',
      atributos: { 'aria-expanded': menu, 'aria-haspopup': 'true', ...(menu ? { 'aria-controls': 'menu-mas' } : {}) },
      onSeleccionar: () => {
        disparador.current = document.querySelector<HTMLElement>('[data-tab="mas"]');
        setMenuEn((o) => (o === pathname ? null : pathname));
      },
    },
  ];

  return (
    <div className="cb relative isolate w-full min-w-0 overflow-x-clip lg:h-[100dvh] lg:overflow-hidden">
      <a href="#contenido" className="cb-btn cb-btn-ink fixed left-3 top-3 z-[100] -translate-y-20 focus:translate-y-0">Saltar al contenido</a>
      <div className="cb-mesh pointer-events-none fixed inset-0 -z-10 overflow-hidden lg:absolute" aria-hidden="true"><i /><i /><i /></div>

      <div className="relative mx-auto flex w-full max-w-[100rem] flex-col lg:h-full">
        <Dock botonMas={<BotonMas abierto={hoja} actual={enMas} onClick={() => setHojaEn((o) => (o === pathname ? null : pathname))} />} />

        <m.header
          className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3.5 px-4 pb-3 pt-4 sm:px-6 lg:grid-cols-[auto_1fr] lg:gap-5 lg:pb-5 lg:pl-[104px] lg:pr-7 lg:pt-[22px]"
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={T({ duration: 0.5, ease: EXPO })}
        >
          <Link to="/" className="inline-flex min-h-11 min-w-0 items-center gap-2.5 rounded-[14px] text-left" aria-label={`${NOMBRE_APP}: resumen`}>
            <span className="grid h-10 w-10 flex-none place-items-center rounded-[13px] bg-[var(--cb-pill)] text-[var(--cb-on-pill)]"><Logo className="h-5 w-5" /></span>
            <span className="truncate text-[17px] font-bold tracking-[-0.02em] max-md:text-[15px]">{NOMBRE_APP}</span>
          </Link>
          <div className="relative hidden min-w-0 justify-self-end lg:block">
            <Pildora variante="tinta" etiqueta="Principal" valor={valor} items={items} />
            <MenuMas abierto={menu} onCerrar={cerrarMenu} disparador={disparador} />
          </div>
        </m.header>

        <main id="contenido" tabIndex={-1} className="cb-scroll min-w-0 flex-1 px-4 pb-[120px] sm:px-6 lg:overflow-y-auto lg:pb-10 lg:pl-[104px] lg:pr-7">
          <div className="mb-5 flex min-h-12 flex-wrap items-center gap-x-6 gap-y-3 max-md:mb-4">
            <Titulo key={pathname} texto={nombre} />
            <div ref={setRanura} className="ml-auto min-w-0 max-sm:ml-0 max-sm:w-full" />
          </div>
          <LimiteError clave={pathname}>
            <Suspense fallback={<EstadoCarga />}>
              <Outlet context={contexto} />
            </Suspense>
          </LimiteError>
        </main>
      </div>

      <HojaMas abierta={hoja} onCerrar={cerrarHoja} />
    </div>
  );
}
