import { afterEach, describe, expect, it, vi } from 'vitest';
import { consulta, enviar, llamar, llamarConCabeceras, obtener } from './cliente';
import { ErrorApi, mensajeError } from './errores';

function responder(cuerpo: BodyInit | null, init: ResponseInit & { tipo?: string } = {}) {
  const { tipo = 'application/json', ...resto } = init;
  return new Response(cuerpo, { ...resto, headers: { 'Content-Type': tipo, ...(resto.headers ?? {}) } });
}

function simular(r: Response | Error) {
  const f = vi.fn(async () => {
    if (r instanceof Error) throw r;
    return r;
  });
  vi.stubGlobal('fetch', f);
  return f;
}

afterEach(() => vi.unstubAllGlobals());

describe('cliente de API', () => {
  it('GET: ruta relativa, sin X-App-Request, mismo origen', async () => {
    const f = simular(responder('{"ok":1}'));
    expect(await obtener('/dashboard', { mes: '2026-12', vacio: '', no: false, nulo: null })).toEqual({ ok: 1 });
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('/api/v1/dashboard?mes=2026-12');
    expect(init.credentials).toBe('same-origin');
    expect(init.headers).not.toHaveProperty('X-App-Request');
    expect(init.headers).toMatchObject({ Accept: 'application/json' });
  });

  it('escrituras llevan X-App-Request y JSON; sin Origin manual', async () => {
    const f = simular(responder('{"id":"1"}', { status: 201 }));
    await enviar('POST', '/cuentas', { nombre: 'Prueba sintética' });
    const [, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.headers).toMatchObject({ 'X-App-Request': '1', 'Content-Type': 'application/json' });
    expect(init.headers).not.toHaveProperty('Origin');
    expect(init.body).toBe('{"nombre":"Prueba sintética"}');
  });

  it('multipart no fija Content-Type', async () => {
    const f = simular(responder('{}'));
    const form = new FormData();
    form.set('archivo', new Blob(['a']), 'x.csv');
    await llamar('POST', '/importaciones', { form });
    const [, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.body).toBe(form);
    expect(init.headers).not.toHaveProperty('Content-Type');
    expect(init.headers).toMatchObject({ 'X-App-Request': '1' });
  });

  it('204 devuelve cuerpo nulo', async () => {
    simular(new Response(null, { status: 204 }));
    expect(await llamar('DELETE', '/reglas/1')).toBeNull();
  });

  it('expone las cabeceras de la respuesta', async () => {
    simular(responder('{}', { headers: { 'X-Clasificacion': 'abc' } }));
    const r = await llamarConCabeceras('POST', '/importaciones/1/confirmar');
    expect(r.cabeceras.get('X-Clasificacion')).toBe('abc');
  });

  it('problem+json se vuelve ErrorApi con campos conocidos y sin cuerpo crudo', async () => {
    simular(
      responder(
        JSON.stringify({
          title: 'Datos inválidos', status: 422, codigo: 'validacion', secreto: 'no',
          errores: [{ campo: 'importe', tipo: 'missing', valor: 'x' }, { raro: 1 }],
        }),
        { status: 422, tipo: 'application/problem+json' },
      ),
    );
    const e = await obtener('/x').catch((x: unknown) => x);
    expect(e).toBeInstanceOf(ErrorApi);
    const err = e as ErrorApi;
    expect([err.estado, err.codigo, err.message]).toEqual([422, 'validacion', 'Datos inválidos']);
    expect(err.errores).toEqual([{ campo: 'importe', tipo: 'missing' }]);
    expect(mensajeError(err)).toBe('Hay datos que no son válidos. Revise el formulario.');
    expect(JSON.stringify(err)).not.toContain('secreto');
  });

  it('error con HTML inesperado: error_http genérico', async () => {
    simular(responder('<html>502</html>', { status: 502, tipo: 'text/html' }));
    const err = (await obtener('/x').catch((x: unknown) => x)) as ErrorApi;
    expect([err.estado, err.codigo]).toEqual([502, 'error_http']);
    expect(mensajeError(err)).toBe('Ocurrió un error.');
  });

  it('éxito con HTML (p. ej. index.html por una ruta mal servida) no es aceptado', async () => {
    simular(responder('<!doctype html>', { tipo: 'text/html' }));
    const err = (await obtener('/x').catch((x: unknown) => x)) as ErrorApi;
    expect(err.codigo).toBe('respuesta_inesperada');
  });

  it('JSON inválido con 200 es respuesta inesperada', async () => {
    simular(responder('{no'));
    expect(((await obtener('/x').catch((x: unknown) => x)) as ErrorApi).codigo).toBe('respuesta_inesperada');
  });

  it('fallo de red: código red, estado 0', async () => {
    simular(new TypeError('Failed to fetch'));
    const err = (await obtener('/x').catch((x: unknown) => x)) as ErrorApi;
    expect([err.estado, err.codigo]).toEqual([0, 'red']);
    expect(mensajeError(err)).toContain('No se pudo conectar');
  });

  it('rechaza rutas absolutas externas', async () => {
    const f = simular(responder('{}'));
    await expect(obtener('https://otro.example/x')).rejects.toThrow(TypeError);
    expect(f).not.toHaveBeenCalled();
  });

  it('consulta ignora vacíos y codifica', () => {
    expect(consulta({ texto: 'a b&c', n: 0, v: true })).toBe('?texto=a+b%26c&n=0&v=true');
    expect(consulta(undefined)).toBe('');
  });

  it('mensajeError con algo que no es ErrorApi', () => {
    expect(mensajeError(new Error('interno'))).toBe('Ocurrió un error inesperado.');
  });
});
