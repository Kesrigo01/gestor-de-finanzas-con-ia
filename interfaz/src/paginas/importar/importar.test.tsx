import { act, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cuenta, diferido, pagina, problema, renderizar, respuesta, simularApi, type Llamada } from '@/lib/ayudas-prueba';
import { notificarPrivacidadCambiada } from '@/lib/privacidad-version';
import Importar from '.';

afterEach(() => vi.unstubAllGlobals());

const consumo = { ia_habilitada: true, estado: 'activa', motivo: null, aviso_80: false, porcentaje_usado: 0, modelo: 'm', mes: '2026-12', tope_usd: '5', gastado_usd: '0', reservado_usd: '0', disponible_usd: '5' };
const perfil = { id: 'p1', nombre: 'Banco', version: 1, activo: true, creado_en: '2026-01-01T00:00:00Z', configuracion: {} };
const imp = (extra: Record<string, unknown> = {}) => ({ id: 'i1', cuenta_id: 'c1', perfil_id: 'p1', estado: 'previa', total: 3, nuevas: 3, duplicadas: 0, errores: 0, posibles_duplicadas: 0, expira_en: '2026-12-04T00:00:00Z', confirmada_en: null, ...extra });
const fila = (numero: number, extra: Record<string, unknown> = {}) => ({
  numero, estado: 'nueva', tipo: 'gasto', descripcion: `ORIGINAL ${numero}`, texto_ia: `TEXTO ${numero}`, fecha: '2026-03-01', importe: '-1000.00',
  accion: null, enviar_ia: true, error_codigo: null, transaccion_candidata_id: null, candidata: null, ...extra,
});
const categoriasEnvio = { categorias: [{ nombre: 'Alimentación', naturaleza: 'gasto' }], categorias_omitidas: 0 };

function api(opts: { filas?: Record<string, unknown>[]; dudosas?: Record<string, unknown>[]; errores?: Record<string, unknown>[]; imp?: Record<string, unknown>; consumo?: unknown; extra?: Record<string, unknown> } = {}) {
  const todas = opts.filas ?? [fila(1), fila(2), fila(3)];
  return simularApi({
    'GET /cuentas': pagina([cuenta('c1', 'Cuenta Prueba')]),
    'GET /perfiles-csv': pagina([perfil]),
    'GET /ia/consumo': opts.consumo ?? consumo,
    'POST /importaciones': imp(opts.imp),
    'GET /importaciones/:id/filas': (l: Llamada) => {
      const e = l.query.get('estado');
      if (e === 'posible_duplicada') return pagina(opts.dudosas ?? []);
      if (e === 'error') return pagina(opts.errores ?? []);
      return pagina(todas, null);
    },
    'GET /clasificacion/categorias-envio': categoriasEnvio,
    'PATCH /importaciones/:id/filas/:n': fila(1),
    'POST /importaciones/:id/confirmar': () => respuesta({ nuevas: 3, duplicadas: 0 }, 200, { 'X-Clasificacion': JSON.stringify({ por_regla: 0, por_cache: 0, por_ia: 0, sugeridas: 0, sin_categoria: 3, ia_estado: null, textos_omitidos: 3 }) }),
    'DELETE /importaciones/:id': null,
    ...opts.extra,
  });
}

async function hastaLaPrevia() {
  renderizar(<Importar />);
  await userEvent.selectOptions(await screen.findByLabelText('Cuenta de destino'), 'c1');
  await userEvent.upload(screen.getByLabelText('Archivo CSV'), new File(['Fecha;Detalle\n'], 'extracto.csv', { type: 'text/csv' }));
  await userEvent.selectOptions(screen.getByLabelText('Perfil CSV'), 'p1');
  await userEvent.click(screen.getByRole('button', { name: 'Continuar' }));
  await screen.findByRole('heading', { name: '3. Revise la previa' });
  await screen.findByTestId('conteos');
}
const tablaIA = () => screen.getByRole('table', { name: 'Textos que se enviarían a la IA, uno por fila de la previa' });
const confirmar = () => screen.getByRole('button', { name: /^Confirmar/ });
const cuerpoConfirmar = (a: ReturnType<typeof api>) => a.de('POST', '/importaciones/i1/confirmar')[0]?.cuerpo;

describe('Importar: lo que sale hacia la IA', () => {
  it('confirmar sin tocar nada no envía ningún texto ni categoría', async () => {
    const a = api();
    await hastaLaPrevia();
    const marcas = within(tablaIA()).getAllByRole('checkbox') as HTMLInputElement[];
    expect(marcas).toHaveLength(3);
    expect(marcas.every((c) => !c.checked)).toBe(true); // desmarcadas por defecto
    expect(confirmar()).toHaveTextContent('Confirmar importación');
    await userEvent.click(confirmar());
    expect(cuerpoConfirmar(a)).toEqual({ aceptar_errores: false, textos_ia: [], categorias_ia: [] });
    const r = await screen.findByTestId('resultado-clasificacion');
    expect(r).toHaveTextContent('3 textos no se enviaron a la IA por no estar aprobados.'); // X-Clasificacion con textos_omitidos
    expect(screen.getByTestId('resultado')).toHaveTextContent('Se importaron 3 movimientos.');
  });

  it('el botón dice cuántos textos envía y viaja solo lo marcado, con las categorías mostradas', async () => {
    const a = api();
    await hastaLaPrevia();
    await userEvent.click(screen.getByLabelText('Enviar el texto de la fila 1'));
    await userEvent.click(screen.getByLabelText('Enviar el texto de la fila 3'));
    expect(screen.getByRole('button', { name: 'Confirmar y enviar 2 textos a la IA' })).toBeInTheDocument();
    expect(screen.getByTestId('ia-resumen')).toHaveTextContent('2 textos marcados de 3');
    await userEvent.click(screen.getByRole('button', { name: 'Confirmar y enviar 2 textos a la IA' }));
    expect(cuerpoConfirmar(a)).toEqual({
      aceptar_errores: false,
      textos_ia: [{ texto: 'TEXTO 1', naturaleza: 'gasto' }, { texto: 'TEXTO 3', naturaleza: 'gasto' }],
      categorias_ia: [{ nombre: 'Alimentación', naturaleza: 'gasto' }],
    });
  });

  it('marcar y desmarcar todos', async () => {
    api();
    await hastaLaPrevia();
    await userEvent.click(screen.getByRole('button', { name: 'Marcar todos' }));
    expect(screen.getByRole('button', { name: 'Confirmar y enviar 3 textos a la IA' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Desmarcar todos' }));
    expect(confirmar()).toHaveTextContent('Confirmar importación');
    expect(screen.getByTestId('ia-resumen')).toHaveTextContent('Si no marca ninguno, no se envía nada a la IA.');
  });

  it('un texto repetido solo sale si todas sus filas están marcadas', async () => {
    const a = api({ filas: [fila(1, { texto_ia: 'IGUAL' }), fila(2, { texto_ia: 'IGUAL' })] });
    await hastaLaPrevia();
    await userEvent.click(screen.getByLabelText('Enviar el texto de la fila 1'));
    expect(confirmar()).toHaveTextContent('Confirmar importación'); // ningún texto aprobado aún
    expect(screen.getByTestId('ia-resumen')).toHaveTextContent('1 texto marcado de 2');
    await userEvent.click(screen.getByLabelText('Enviar el texto de la fila 2'));
    expect(screen.getByRole('button', { name: 'Confirmar y enviar 1 texto a la IA' })).toBeInTheDocument();
    await userEvent.click(confirmar());
    expect((cuerpoConfirmar(a) as { textos_ia: unknown[] }).textos_ia).toEqual([{ texto: 'IGUAL', naturaleza: 'gasto' }]);
  });

  it('el mismo texto como gasto y como ingreso son dos textos distintos', async () => {
    const a = api({ filas: [fila(1, { texto_ia: 'IGUAL' }), fila(2, { texto_ia: 'IGUAL', tipo: 'ingreso' })] });
    await hastaLaPrevia();
    await userEvent.click(screen.getByLabelText('Enviar el texto de la fila 2'));
    await userEvent.click(confirmar());
    expect((cuerpoConfirmar(a) as { textos_ia: unknown[] }).textos_ia).toEqual([{ texto: 'IGUAL', naturaleza: 'ingreso' }]);
  });

  it('si falla /ia/consumo no se ofrece envío ni viaja ninguna aprobación', async () => {
    const a = api({ consumo: problema(500, 'error_interno') });
    await hastaLaPrevia();
    expect(screen.getByText(/No se pudo comprobar el estado de la IA/)).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: /Textos que se enviarían/ })).toBeNull();
    await userEvent.click(confirmar());
    expect(cuerpoConfirmar(a)).toEqual({ aceptar_errores: false });
    expect(a.de('GET', '/clasificacion/categorias-envio')).toHaveLength(0);
  });

  it('con la IA agotada o apagada no hay lista de envío', async () => {
    api({ consumo: { ...consumo, estado: 'tope_agotado' } });
    await hastaLaPrevia();
    expect(screen.queryByRole('table', { name: /Textos que se enviarían/ })).toBeNull();
    expect(screen.getByText(/tope mensual agotado/)).toBeInTheDocument();
  });

  it('si falla la lista de categorías de envío, no hay envío y se puede reintentar', async () => {
    let n = 0;
    const a = api({ extra: { 'GET /clasificacion/categorias-envio': () => (++n === 1 ? problema(500, 'error_interno') : categoriasEnvio) } });
    await hastaLaPrevia();
    expect(await screen.findByText(/No se pudieron preparar los textos para la IA/)).toBeInTheDocument();
    await userEvent.click(confirmar());
    expect(cuerpoConfirmar(a)).toEqual({ aceptar_errores: false });
  });

  it('un reintento de la lista de envío vuelve con las casillas desmarcadas', async () => {
    let n = 0;
    api({ extra: { 'GET /clasificacion/categorias-envio': () => (++n === 1 ? problema(500, 'error_interno') : categoriasEnvio) } });
    await hastaLaPrevia();
    await userEvent.click(await screen.findByRole('button', { name: 'Reintentar' }));
    await screen.findByRole('table', { name: /Textos que se enviarían/ });
    expect((within(tablaIA()).getAllByRole('checkbox') as HTMLInputElement[]).every((c) => !c.checked)).toBe(true);
  });

  it('un cambio de palabras ocultas invalida los textos y se confirma sin envío', async () => {
    const a = api();
    await hastaLaPrevia();
    await userEvent.click(screen.getByRole('button', { name: 'Marcar todos' }));
    act(() => notificarPrivacidadCambiada());
    expect(await screen.findByText(/Las palabras ocultas cambiaron/)).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: /Textos que se enviarían/ })).toBeNull();
    await userEvent.click(confirmar());
    expect(cuerpoConfirmar(a)).toEqual({ aceptar_errores: false });
  });

  it('el texto hostil de la IA se muestra como texto', async () => {
    api({ filas: [fila(1, { texto_ia: '<img src=x onerror=alert(1)>TIENDA' })] });
    await hastaLaPrevia();
    expect(tablaIA()).toHaveTextContent('<img src=x onerror=alert(1)>TIENDA');
    expect(tablaIA().querySelector('img')).toBeNull();
  });

  it('sin filas nuevas no hay nada que enviar', async () => {
    const a = api({ imp: { nuevas: 0, duplicadas: 3 } });
    await hastaLaPrevia();
    expect(screen.queryByRole('table', { name: /Textos que se enviarían/ })).toBeNull();
    expect(a.de('GET', '/clasificacion/categorias-envio')).toHaveLength(0);
  });

  it('el doble clic en confirmar importa una vez', async () => {
    const d = diferido<Response>();
    const a = api({ extra: { 'POST /importaciones/:id/confirmar': () => d.p } });
    await hastaLaPrevia();
    await userEvent.click(confirmar());
    await userEvent.click(confirmar());
    expect(confirmar()).toBeDisabled();
    expect(a.de('POST', '/importaciones/i1/confirmar')).toHaveLength(1);
    await act(async () => d.ok(respuesta({ nuevas: 3, duplicadas: 0 })));
    expect(await screen.findByTestId('resultado')).toBeInTheDocument();
    expect(screen.getByTestId('resultado-clasificacion')).toHaveTextContent('No se pudo clasificar automáticamente'); // sin cabecera
  });
});

describe('Importar: duplicados y errores', () => {
  const dud = (n: number, extra: Record<string, unknown> = {}) =>
    fila(n, { estado: 'posible_duplicada', texto_ia: null, candidata: { fecha: '2026-03-01', descripcion: `MANUAL ${n}`, importe: '-1000.00' }, ...extra });

  it('todas las páginas de posibles duplicados y confirmar solo tras decidirlas', async () => {
    const a = api({
      imp: { posibles_duplicadas: 2, nuevas: 1 }, consumo: { ...consumo, ia_habilitada: false },
      extra: { 'GET /importaciones/:id/filas': (l: Llamada) => {
        const e = l.query.get('estado');
        if (e === 'posible_duplicada') return l.query.get('cursor') ? pagina([dud(2)]) : pagina([dud(1)], 'sig');
        if (e === 'error') return pagina([]);
        return pagina([fila(3)]);
      } },
    });
    await hastaLaPrevia();
    expect(a.llamadas.filter((l) => l.query.get('estado') === 'posible_duplicada')).toHaveLength(2);
    expect(within(screen.getByRole('table', { name: 'Posibles duplicados' })).getAllByRole('row')).toHaveLength(3);
    expect(confirmar()).toBeDisabled();
    expect(screen.getByTestId('motivo-confirmar')).toHaveTextContent('Falta decidir 2 posibles duplicados.');
    await userEvent.selectOptions(screen.getByLabelText('Decisión para la fila 1'), 'importar');
    await userEvent.selectOptions(screen.getByLabelText('Decisión para la fila 2'), 'vincular');
    expect(a.de('PATCH', '/importaciones/i1/filas/2')[0]?.cuerpo).toEqual({ accion: 'vincular' });
    expect(confirmar()).toBeEnabled();
  });

  it('vincular solo se ofrece con candidata vigente', async () => {
    api({ imp: { posibles_duplicadas: 1 }, dudosas: [dud(1, { candidata: null })], consumo: { ...consumo, ia_habilitada: false } });
    await hastaLaPrevia();
    const opciones = within(screen.getByLabelText('Decisión para la fila 1')).getAllByRole('option').map((o) => o.textContent);
    expect(opciones).not.toContain('Vincular al movimiento existente');
    expect(opciones).toEqual(expect.arrayContaining(['Importar igualmente', 'Omitir']));
    expect(screen.getByText(/fue anulado/)).toBeInTheDocument();
  });

  it('una decisión que falla vuelve a quedar pendiente', async () => {
    api({ imp: { posibles_duplicadas: 1 }, dudosas: [dud(1)], consumo: { ...consumo, ia_habilitada: false }, extra: { 'PATCH /importaciones/:id/filas/:n': problema(409, 'importacion_vencida') } });
    await hastaLaPrevia();
    await userEvent.selectOptions(screen.getByLabelText('Decisión para la fila 1'), 'omitir');
    expect(await screen.findByText('La previa venció. Vuelva a cargar el archivo.')).toBeInTheDocument();
    expect(screen.getByLabelText('Decisión para la fila 1')).toHaveValue('');
    expect(confirmar()).toBeDisabled();
  });

  it('las decisiones ya tomadas se respetan al recargar la previa', async () => {
    api({ imp: { posibles_duplicadas: 1 }, dudosas: [dud(1, { accion: 'omitir' })], consumo: { ...consumo, ia_habilitada: false } });
    await hastaLaPrevia();
    expect(screen.getByLabelText('Decisión para la fila 1')).toHaveValue('omitir');
    expect(confirmar()).toBeEnabled();
  });

  it('las filas con error exigen aceptar omitirlas', async () => {
    const a = api({ imp: { errores: 1 }, errores: [fila(2, { estado: 'error', error_codigo: 'fecha_invalida', texto_ia: null })], consumo: { ...consumo, ia_habilitada: false } });
    await hastaLaPrevia();
    expect(confirmar()).toBeDisabled();
    expect(screen.getByTestId('motivo-confirmar')).toHaveTextContent('Marque que acepta omitir las filas con error');
    expect(screen.getByRole('table', { name: 'Filas con error' })).toHaveTextContent('La fecha no coincide con el formato del perfil.');
    await userEvent.click(screen.getByLabelText('Acepto omitir las filas con error'));
    await userEvent.click(confirmar());
    expect(cuerpoConfirmar(a)).toEqual({ aceptar_errores: true });
  });

  it('un error de confirmación se muestra y permite repetir', async () => {
    let n = 0;
    api({ consumo: { ...consumo, ia_habilitada: false }, extra: { 'POST /importaciones/:id/confirmar': () => (++n === 1 ? problema(409, 'importacion_vencida') : respuesta({ nuevas: 3, duplicadas: 0 })) } });
    await hastaLaPrevia();
    await userEvent.click(confirmar());
    expect(await screen.findByText('La previa venció. Vuelva a cargar el archivo.')).toBeInTheDocument();
    await userEvent.click(confirmar());
    expect(await screen.findByTestId('resultado')).toBeInTheDocument();
  });

  it('descartar borra la previa y vuelve al paso 1', async () => {
    const a = api({ consumo: { ...consumo, ia_habilitada: false } });
    await hastaLaPrevia();
    await userEvent.click(screen.getByRole('button', { name: 'Descartar' }));
    expect(await screen.findByRole('heading', { name: '1. Elija la cuenta y el archivo CSV' })).toBeInTheDocument();
    expect(a.de('DELETE', '/importaciones/i1')).toHaveLength(1);
    expect(screen.queryByTestId('conteos')).toBeNull();
  });
});

describe('Importar: paso 1', () => {
  it('sin cuentas activas pide crear una', async () => {
    simularApi({ 'GET /cuentas': pagina([cuenta('c1', 'Inactiva', false)]), 'GET /perfiles-csv': pagina([]), 'GET /ia/consumo': consumo });
    renderizar(<Importar />);
    expect(await screen.findByText('Primero cree una cuenta')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ir a cuentas' })).toHaveAttribute('href', '/cuentas');
  });

  it('valida cuenta y archivo antes de llamar a la API', async () => {
    const a = api();
    renderizar(<Importar />);
    await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }));
    expect(screen.getByText('Elija la cuenta de destino.')).toBeInTheDocument();
    expect(screen.getByText('Elija un archivo CSV.')).toBeInTheDocument();
    expect(screen.getByLabelText('Cuenta de destino')).toHaveFocus();
    expect(a.de('POST', '/importaciones')).toHaveLength(0);
    expect(a.de('POST', '/perfiles-csv/inspeccionar')).toHaveLength(0);
  });

  it('un error al crear la previa se muestra junto al archivo', async () => {
    api({ extra: { 'POST /importaciones': problema(409, 'archivo_duplicado') } });
    renderizar(<Importar />);
    await userEvent.selectOptions(await screen.findByLabelText('Cuenta de destino'), 'c1');
    await userEvent.upload(screen.getByLabelText('Archivo CSV'), new File(['x'], 'e.csv', { type: 'text/csv' }));
    await userEvent.selectOptions(screen.getByLabelText('Perfil CSV'), 'p1');
    await userEvent.click(screen.getByRole('button', { name: 'Continuar' }));
    expect(await screen.findByText('Este archivo ya se importó en esa cuenta. Reimportarlo no agrega nada.')).toBeInTheDocument();
    expect(screen.getByLabelText('Archivo CSV')).toHaveAttribute('aria-invalid', 'true');
  });

  it('el perfil elegido viaja con la cuenta y el archivo, y la API recibe X-App-Request por el cliente', async () => {
    const a = api();
    await hastaLaPrevia();
    const form = a.de('POST', '/importaciones')[0]?.cuerpo as FormData;
    expect(form.get('cuenta_id')).toBe('c1');
    expect(form.get('perfil_id')).toBe('p1');
    expect((form.get('archivo') as File).name).toBe('extracto.csv');
    const llamada = (fetch as unknown as { mock: { calls: Array<[string, RequestInit]> } }).mock.calls.find(([u]) => u.endsWith('/importaciones'));
    expect((llamada?.[1].headers as Record<string, string>)['X-App-Request']).toBe('1');
  });
});

describe('Importar: perfil por el asistente', () => {
  const inspeccion = { columnas: ['Fecha', 'Detalle', 'Valor'], filas: [['01/03/2026', '<b>COMPRA</b>', '-1.000,00']], sugerido: { codificacion: 'utf-8-sig', delimitador: ',' } };
  const perfilNuevo = (version: number) => ({ ...perfil, id: 'p2', nombre: 'Banco X', version });

  async function hastaElPerfil() {
    renderizar(<Importar />);
    await userEvent.selectOptions(await screen.findByLabelText('Cuenta de destino'), 'c1');
    await userEvent.upload(screen.getByLabelText('Archivo CSV'), new File(['x'], 'e.csv', { type: 'text/csv' }));
    await userEvent.click(screen.getByRole('button', { name: 'Continuar' }));
    await screen.findByRole('heading', { name: '2. Cree el perfil' });
  }
  async function llenar() {
    await userEvent.type(screen.getByLabelText('Nombre del perfil'), 'Banco X');
    await userEvent.selectOptions(screen.getByLabelText('Columna de la fecha'), 'Fecha');
    await userEvent.selectOptions(screen.getByLabelText('Columna de la descripción'), 'Detalle');
    await userEvent.selectOptions(screen.getByLabelText('Columna del importe'), 'Valor');
  }

  it('muestra las filas como texto y valida columnas y nombre', async () => {
    api({ extra: { 'POST /perfiles-csv/inspeccionar': inspeccion } });
    await hastaElPerfil();
    expect(screen.getByRole('table', { name: 'Primeras filas del archivo' })).toHaveTextContent('<b>COMPRA</b>');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar perfil y ver la previa' }));
    expect(screen.getByText('Escriba un nombre para el perfil.')).toBeInTheDocument();
    expect(screen.getByText('Elija la columna del importe.')).toBeInTheDocument();
    expect(screen.getByLabelText('Nombre del perfil')).toHaveFocus();
  });

  it('un reintento reutiliza el perfil y un cambio de configuración crea otra versión', async () => {
    let previas = 0;
    const a = api({
      extra: {
        'POST /perfiles-csv/inspeccionar': inspeccion,
        'POST /perfiles-csv': perfilNuevo(1),
        'PUT /perfiles-csv/:id': perfilNuevo(2),
        'POST /importaciones': () => (++previas <= 2 ? problema(500, 'error_interno') : imp({ perfil_id: 'p2' })),
      },
    });
    await hastaElPerfil();
    await llenar();
    const guardar = screen.getByRole('button', { name: 'Guardar perfil y ver la previa' });
    await userEvent.click(guardar);
    expect(await screen.findByText('Ocurrió un error interno. Intente de nuevo.')).toBeInTheDocument();
    await userEvent.click(guardar); // mismo perfil: se reutiliza
    await screen.findByText('Ocurrió un error interno. Intente de nuevo.');
    expect(a.de('POST', '/perfiles-csv')).toHaveLength(1);
    expect(a.de('PUT', '/perfiles-csv/p2')).toHaveLength(0);
    await userEvent.type(screen.getByLabelText(/Textos que marcan una transferencia/), 'PAGO TARJETA');
    await userEvent.click(guardar); // configuración distinta: nueva versión
    expect(await screen.findByRole('heading', { name: '3. Revise la previa' })).toBeInTheDocument();
    expect(a.de('POST', '/perfiles-csv')).toHaveLength(1);
    expect(a.de('PUT', '/perfiles-csv/p2')).toHaveLength(1);
    expect((a.de('PUT', '/perfiles-csv/p2')[0]?.cuerpo as { configuracion: { patrones_transferencia: string[] } }).configuracion.patrones_transferencia).toEqual(['PAGO TARJETA']);
  });

  it('un nombre repetido y un formato de fecha inválido se señalan en su campo', async () => {
    let n = 0;
    api({
      extra: {
        'POST /perfiles-csv/inspeccionar': inspeccion,
        'POST /perfiles-csv': () => (++n === 1 ? problema(409, 'nombre_duplicado') : new Response(JSON.stringify({ codigo: 'validacion', title: 'x', errores: [{ campo: 'formato_fecha', tipo: 'value_error' }] }), { status: 422, headers: { 'Content-Type': 'application/problem+json' } })),
      },
    });
    await hastaElPerfil();
    await llenar();
    await userEvent.click(screen.getByRole('button', { name: 'Guardar perfil y ver la previa' }));
    expect(await screen.findByText('Ya existe un perfil con ese nombre.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Guardar perfil y ver la previa' }));
    expect(await screen.findByText(/Debe incluir día, mes y año explícitos/)).toBeInTheDocument();
  });

  it('aplica una sola vez la codificación y el delimitador detectados', async () => {
    let n = 0;
    const a = api({ extra: { 'POST /perfiles-csv/inspeccionar': () => (++n === 1 ? { ...inspeccion, sugerido: { codificacion: 'cp1252', delimitador: ';' } } : inspeccion) } });
    await hastaElPerfil();
    expect(a.de('POST', '/perfiles-csv/inspeccionar')).toHaveLength(2);
    expect(screen.getByLabelText('Codificación')).toHaveValue('cp1252');
    expect(screen.getByLabelText('Delimitador')).toHaveValue(';');
    expect(await screen.findByText('Se ajustaron la codificación y el delimitador según el archivo.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Volver' }));
    await userEvent.selectOptions(screen.getByLabelText('Codificación'), 'latin-1'); // ahora manda la persona
    await userEvent.click(screen.getByRole('button', { name: 'Continuar' }));
    await screen.findByRole('heading', { name: '2. Cree el perfil' });
    expect(a.de('POST', '/perfiles-csv/inspeccionar')).toHaveLength(3);
    expect(screen.getByLabelText('Codificación')).toHaveValue('latin-1');
  });

  it('los campos de cada modo de importe solo existen en su modo', async () => {
    api({ extra: { 'POST /perfiles-csv/inspeccionar': inspeccion } });
    await hastaElPerfil();
    expect(screen.queryByLabelText('Columna del débito')).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText('Cómo viene el importe'), 'debito_credito');
    expect(screen.getByLabelText('Columna del débito')).toBeInTheDocument();
    expect(screen.queryByLabelText('Columna del importe')).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText('Cómo viene el importe'), 'importe_indicador');
    expect(screen.getByLabelText('Columna del indicador')).toBeInTheDocument();
    expect(screen.getByLabelText('Valor que indica débito')).toHaveValue('D');
  });
});
