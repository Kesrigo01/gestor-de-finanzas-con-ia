import { describe, expect, it } from 'vitest';
import { leerClasificacion, textoClasificacion } from './resultado';

const base = { por_regla: 1, por_cache: 0, por_ia: 2, sugeridas: 1, sin_categoria: 0, ia_estado: 'usada', textos_omitidos: 0 };

describe('X-Clasificacion', () => {
  it('lee la cabecera con textos_omitidos', () => {
    expect(leerClasificacion(JSON.stringify({ ...base, textos_omitidos: 3 }))?.textos_omitidos).toBe(3);
  });
  it('una cabecera ausente, rota o ajena no rompe', () => {
    expect(leerClasificacion(null)).toBeNull();
    expect(leerClasificacion('no es json')).toBeNull();
    expect(leerClasificacion('7')).toBeNull();
    expect(leerClasificacion('{"por_regla":"x","ia_estado":5}')).toEqual({ por_regla: 0, por_cache: 0, por_ia: 0, sugeridas: 0, sin_categoria: 0, ia_estado: null, textos_omitidos: 0 });
  });
  it('el texto cuenta cada origen sin sumarlos', () => {
    const t = textoClasificacion({ ...base, por_cache: 4 });
    expect(t).toContain('1 por regla');
    expect(t).toContain('4 por respuestas guardadas');
    expect(t).toContain('2 por IA');
    expect(t).toContain('La IA clasificó los textos enviados.');
  });
  it('avisa de los textos no aprobados', () => {
    expect(textoClasificacion({ ...base, ia_estado: null, textos_omitidos: 2 })).toContain('2 textos no se enviaron a la IA por no estar aprobados.');
    expect(textoClasificacion({ ...base, ia_estado: null, textos_omitidos: 1 })).toContain('1 texto no se envió');
  });
  it('sin cabecera, orienta hacia Clasificación', () => {
    expect(textoClasificacion(null)).toContain('«Clasificación»');
  });
});
