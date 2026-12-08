/** Preferencias del dispositivo en localStorage. Nunca datos financieros, filtros ni borradores. */
export const TEMAS = ['claro', 'oscuro', 'sistema'] as const;
export const PALETAS = ['mono', 'pastel', 'ocean', 'sage'] as const;
export type Tema = (typeof TEMAS)[number];
export type Paleta = (typeof PALETAS)[number];

export const CLAVE_TEMA = 'gestor.tema';
export const CLAVE_PALETA = 'gestor.paleta';
export const TEMA_PREDETERMINADO: Tema = 'sistema';
export const PALETA_PREDETERMINADA: Paleta = 'mono';

export const NOMBRES_PALETA: Record<Paleta, string> = {
  mono: 'Mono',
  pastel: 'Pastel',
  ocean: 'Océano',
  sage: 'Salvia',
};

function leer<T extends string>(clave: string, validos: readonly T[], porDefecto: T): T {
  try {
    const v = window.localStorage.getItem(clave);
    return (validos as readonly string[]).includes(v ?? '') ? (v as T) : porDefecto;
  } catch {
    return porDefecto; // almacenamiento bloqueado
  }
}

export const leerTema = () => leer(CLAVE_TEMA, TEMAS, TEMA_PREDETERMINADO);
export const leerPaleta = () => leer(CLAVE_PALETA, PALETAS, PALETA_PREDETERMINADA);

export function temaOscuro(tema: Tema): boolean {
  if (tema === 'sistema') return window.matchMedia('(prefers-color-scheme: dark)').matches;
  return tema === 'oscuro';
}

/** Refleja las preferencias en <html>, igual que public/tema.js. */
export function aplicar(tema: Tema, paleta: Paleta, raiz: HTMLElement = document.documentElement): void {
  raiz.setAttribute('data-theme', temaOscuro(tema) ? 'dark' : 'light');
  raiz.setAttribute('data-palette', paleta);
}

function guardar(clave: string, valor: string): void {
  try {
    window.localStorage.setItem(clave, valor);
  } catch {
    /* sin almacenamiento: vale solo para esta sesión */
  }
}

export function guardarTema(tema: Tema): void {
  guardar(CLAVE_TEMA, tema);
  aplicar(tema, leerPaleta());
}

export function guardarPaleta(paleta: Paleta): void {
  guardar(CLAVE_PALETA, paleta);
  aplicar(leerTema(), paleta);
}

/** Notifica cambios hechos en otra pestaña (evento storage) o del sistema. Devuelve la baja. */
export function suscribir(avisar: () => void): () => void {
  const alAlmacenar = (e: StorageEvent) => {
    if (e.key === null || e.key === CLAVE_TEMA || e.key === CLAVE_PALETA) {
      aplicar(leerTema(), leerPaleta());
      avisar();
    }
  };
  const mq = window.matchMedia('(prefers-color-scheme: dark)');
  const alSistema = () => {
    if (leerTema() === 'sistema') {
      aplicar('sistema', leerPaleta());
      avisar();
    }
  };
  window.addEventListener('storage', alAlmacenar);
  mq.addEventListener('change', alSistema);
  return () => {
    window.removeEventListener('storage', alAlmacenar);
    mq.removeEventListener('change', alSistema);
  };
}
