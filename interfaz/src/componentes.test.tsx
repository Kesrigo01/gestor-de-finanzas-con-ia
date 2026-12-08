import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState, type ReactNode } from 'react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BarrasLente } from '@/components/graficos/barras-lente';
import { Calendario } from '@/components/graficos/calendario';
import { Dona } from '@/components/graficos/dona';
import { Medidor } from '@/components/graficos/medidor';
import { Marco } from '@/components/marco/marco';
import { Cuenta } from '@/components/ui/cuenta';
import { Hoja } from '@/components/ui/hoja';
import { Segmentado } from '@/components/ui/segmentado';
import { DURACION_EXITO_MS, ProveedorToast, useToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';
import { calendarioMuestra, distribucionMuestra, evolucionMuestra, presupuestoExcedidoMuestra, presupuestoMuestra } from '@/muestra/datos';
import { Rutas } from './rutas';

const N = ' ';
const Envuelto = ({ children, ruta = '/' }: { children: ReactNode; ruta?: string }) => (
  <ProveedorMovimiento><ProveedorToast><MemoryRouter initialEntries={[ruta]}>{children}</MemoryRouter></ProveedorToast></ProveedorMovimiento>
);

beforeEach(() => { window.__reducir = true; });
afterEach(() => { window.__reducir = false; vi.useRealTimers(); });

describe('Cuenta', () => {
  it('el texto accesible y el cuadro final son el texto exacto del servidor (movimiento reducido)', () => {
    const { container } = render(<Envuelto><Cuenta valor={1234567.8} texto="exacto 1.234.567,80" formato={(n) => String(n)} /></Envuelto>);
    expect(container.querySelector('.sr-only')).toHaveTextContent('exacto 1.234.567,80');
    expect(container.querySelector('[aria-hidden="true"]')).toHaveTextContent('exacto 1.234.567,80');
  });
});

describe('Segmentado', () => {
  function Prueba() {
    const [v, setV] = useState<'a' | 'b' | 'c'>('a');
    return <Envuelto><Segmentado etiqueta="Serie" valor={v} onCambio={setV} items={[{ id: 'a', etiqueta: 'A' }, { id: 'b', etiqueta: 'B' }, { id: 'c', etiqueta: 'C' }]} /></Envuelto>;
  }
  it('es un grupo de radios con flechas nativas', async () => {
    render(<Prueba />);
    expect(screen.getByRole('group', { name: 'Serie' })).toBeInTheDocument();
    const a = screen.getByRole('radio', { name: 'A' });
    expect(a).toBeChecked();
    await userEvent.click(screen.getByRole('radio', { name: 'C' }));
    expect(screen.getByRole('radio', { name: 'C' })).toBeChecked();
  });
});

describe('Hoja', () => {
  it('abre como diálogo modal, se titula y cierra con Escape/cancel', () => {
    const cerrar = vi.fn();
    const { rerender } = render(<Hoja abierta={false} onCerrar={cerrar} titulo="Más páginas"><button>Dentro</button></Hoja>);
    expect(screen.queryByText('Dentro')).toBeNull();
    rerender(<ProveedorMovimiento><Hoja abierta onCerrar={cerrar} titulo="Más páginas"><button>Dentro</button></Hoja></ProveedorMovimiento>);
    const d = document.querySelector('dialog');
    expect(d).toHaveAttribute('open');
    expect(d).toHaveAttribute('aria-labelledby');
    expect(screen.getByRole('heading', { name: 'Más páginas' })).toBeInTheDocument();
    fireEvent(d as HTMLDialogElement, new Event('cancel', { cancelable: true }));
    expect(cerrar).toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Cerrar' }));
    expect(cerrar).toHaveBeenCalledTimes(2);
  });
});

describe('Toast', () => {
  function Boton() {
    const t = useToast();
    return <><button onClick={() => t.avisar('Guardado')}>ok</button><button onClick={() => t.fallar('Falló')}>ko</button></>;
  }
  it('éxito se cierra a los 6 s; error persiste, es alert y se cierra a mano', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    render(<Envuelto><Boton /></Envuelto>);
    fireEvent.click(screen.getByText('ok'));
    fireEvent.click(screen.getByText('ko'));
    expect(screen.getByRole('status')).toHaveTextContent('Guardado');
    expect(screen.getByRole('alert')).toHaveTextContent('Falló');
    act(() => { vi.advanceTimersByTime(DURACION_EXITO_MS + 1000); });
    await waitFor(() => expect(screen.queryByText('Guardado')).toBeNull());
    expect(screen.getByRole('alert')).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Cerrar aviso' }));
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
  });
});

describe('BarrasLente', () => {
  it('un botón por mes con los tres importes; Enter y flechas cambian el mes; tabla equivalente', async () => {
    render(<Envuelto><BarrasLente evolucion={evolucionMuestra} /></Envuelto>);
    const grupo = screen.getByRole('group', { name: /Evolución mensual/ });
    const botones = within(grupo).getAllByRole('button');
    expect(botones).toHaveLength(12);
    expect(botones[0]?.getAttribute('aria-label')).toBe('enero de 2026: sin datos');
    expect(botones[11]?.getAttribute('aria-label')).toBe(`diciembre de 2026: gasto $${N}3.290.000, ingreso $${N}2.100.000, balance -$${N}1.190.000`);
    expect(botones[11]).toHaveAttribute('tabindex', '0');
    botones[11]?.focus();
    await userEvent.keyboard('{ArrowLeft}');
    expect(botones[10]).toHaveFocus();
    expect(botones[10]).toHaveAttribute('aria-pressed', 'true');
    await userEvent.keyboard('{Home}');
    expect(botones[0]).toHaveFocus();
    await userEvent.keyboard('{Enter}');
    expect(botones[0]).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('table', { name: /por mes/i })).toBeInTheDocument();
  });
  it('cambia de serie sin romperse (balance con negativos)', async () => {
    render(<Envuelto><BarrasLente evolucion={evolucionMuestra} /></Envuelto>);
    await userEvent.click(screen.getByRole('radio', { name: 'Balance' }));
    expect(screen.getByRole('radio', { name: 'Balance' })).toBeChecked();
  });
  it('sin promedios no dibuja la línea ni falla', () => {
    render(<Envuelto><BarrasLente evolucion={{ meses: evolucionMuestra.meses, promedios: null }} /></Envuelto>);
    expect(screen.queryByText(/promedio/i)).toBeNull();
  });
  it('todos los meses sin datos', () => {
    const vacio = { meses: evolucionMuestra.meses.map((m) => ({ ...m, tiene_datos: false })), promedios: null };
    render(<Envuelto><BarrasLente evolucion={vacio} /></Envuelto>);
    expect(screen.getAllByText('Sin datos').length).toBeGreaterThan(0);
  });
});

describe('Calendario', () => {
  it('tabla con celdas por día, roving tabindex y flechas; días fuera del mes vacíos', async () => {
    render(<Envuelto><Calendario datos={calendarioMuestra} /></Envuelto>);
    const celdas = screen.getAllByRole('button').filter((b) => /movimiento/.test(b.getAttribute('aria-label') ?? ''));
    expect(celdas).toHaveLength(31);
    expect(celdas.filter((c) => c.getAttribute('tabindex') === '0')).toHaveLength(1);
    expect(celdas[0]?.getAttribute('aria-label')).toMatch(/martes 1 dic 2026/);
    celdas[0]?.focus();
    await userEvent.keyboard('{ArrowRight}');
    expect(celdas[1]).toHaveFocus(); // 2 dic, miércoles
    await userEvent.keyboard('{ArrowDown}');
    expect(celdas[8]).toHaveFocus(); // 9 dic
    expect(screen.getByRole('columnheader', { name: 'lun' })).toBeInTheDocument();
    // el 30 de diciembre es un reembolso neto: sin color, con importe exacto y aviso
    expect(celdas[29]?.getAttribute('aria-label')).toMatch(/reembolso neto/);
    expect(celdas[29]?.getAttribute('aria-label')).toMatch(/-\$\s35\.000,00/);
    expect(celdas[29]?.style.background).toContain('--cb-heat-0');
    expect(screen.getByRole('table')).toBeInTheDocument();
  });
});

describe('Dona y Medidor', () => {
  it('la lista es el control, con porcentajes del servidor; el dibujo es decorativo', async () => {
    const { container } = render(<Envuelto><Dona datos={distribucionMuestra} total={`$${N}3.290.000`} /></Envuelto>);
    const b = screen.getAllByRole('button').find((x) => x.getAttribute('aria-label') === `Vivienda: $${N}1.263.000 (38,2${N}%)`) as HTMLElement;
    expect(b).toBeDefined();
    await userEvent.click(b);
    expect(b).toHaveAttribute('aria-pressed', 'true');
    expect(container.querySelector('svg')?.closest('[aria-hidden="true"]')).not.toBeNull();
    expect(screen.getByText(/1 categoría con reembolso neto/)).toBeInTheDocument();
  });
  it('medidor: texto exacto, fórmula, categorías y estado excedido; sin datos: vacío con enlace', () => {
    const { unmount } = render(<Envuelto><Medidor datos={presupuestoMuestra} /></Envuelto>);
    expect(screen.getByText(/Quedan/).textContent).toMatch(/Quedan\s\$\s910\.000/);
    expect(screen.getByText(/Incluye: Vivienda/)).toBeInTheDocument();
    expect(screen.getByRole('img').getAttribute('aria-label')).toBe(`Presupuesto usado: 78,3${N}%`);
    unmount();
    render(<Envuelto><Medidor datos={presupuestoExcedidoMuestra} /></Envuelto>);
    expect(screen.getByText(/Excedido en/).textContent).toMatch(/\$\s345\.000/);
    expect(screen.getByRole('img').getAttribute('aria-label')).toMatch(/111,5.*excedido/);
    cleanupMedidor();
    render(<Envuelto><Medidor datos={null} /></Envuelto>);
    expect(screen.getByRole('link', { name: 'Fijar presupuestos' })).toHaveAttribute('href', '/presupuestos');
  });
});
function cleanupMedidor() {
  document.body.innerHTML = '';
}

describe('Marco y rutas', () => {
  const app = (ruta: string) => render(<Envuelto ruta={ruta}><Rutas /></Envuelto>);
  it('navegación principal con enlaces y aria-current', async () => {
    // el contenido de la ruta lo prueba cada pantalla: aquí solo el marco (título, navegación, enlace de salto)
    const fetchOriginal = globalThis.fetch;
    globalThis.fetch = (async () => new Response(JSON.stringify({ items: [], siguiente: null }), { status: 200, headers: { 'Content-Type': 'application/json' } })) as typeof fetch;
    app('/movimientos');
    const nav = screen.getByRole('navigation', { name: 'Principal' });
    expect(within(nav).getByRole('link', { name: 'Movimientos' })).toHaveAttribute('aria-current', 'page');
    expect(within(nav).getByRole('link', { name: 'Resumen' })).not.toHaveAttribute('aria-current');
    expect(await screen.findByRole('heading', { level: 1, name: 'Movimientos' })).toBeInTheDocument();
    expect(document.getElementById('contenido')).toContainElement(screen.getByRole('heading', { level: 1, name: 'Movimientos' }));
    expect(screen.getByRole('link', { name: 'Saltar al contenido' })).toHaveAttribute('href', '#contenido');
    expect(document.title).toBe('Movimientos · Gestor de finanzas');
    globalThis.fetch = fetchOriginal;
  });
  it('ruta desconocida: 404 de la SPA', async () => {
    app('/no-existe');
    expect(await screen.findByText('No existe esta página.')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ir al resumen' })).toBeInTheDocument();
  });
  it('menú Más: se abre, lista páginas, Escape lo cierra y devuelve el foco', async () => {
    app('/');
    const mas = screen.getAllByRole('button', { name: /^Más/ }).find((b) => b.getAttribute('data-tab') === 'mas') as HTMLElement;
    await userEvent.click(mas);
    expect(mas).toHaveAttribute('aria-expanded', 'true');
    const menu = screen.getByRole('navigation', { name: 'Más páginas' });
    expect(within(menu).getByRole('link', { name: 'Reglas' })).toBeInTheDocument();
    await userEvent.keyboard('{Escape}');
    expect(mas).toHaveFocus();
  });
  it('la copia decorativa de la píldora no recibe foco ni se anuncia', () => {
    app('/');
    const nav = screen.getByRole('navigation', { name: 'Principal' });
    const copia = nav.querySelector('span[aria-hidden="true"]');
    expect(copia?.querySelectorAll('a,button')).toHaveLength(0);
  });
  it('Marco solo no exige datos', () => {
    render(<Envuelto><Routes><Route element={<Marco titulo="Prueba" />}><Route path="/" element={<p>hola</p>} /></Route></Routes></Envuelto>);
    expect(screen.getByText('hola')).toBeInTheDocument();
  });
});
