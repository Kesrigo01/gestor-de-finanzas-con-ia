import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { problema, renderizar, simularApi } from '@/lib/ayudas-prueba';
import { versionPrivacidad } from '@/lib/privacidad-version';
import Ajustes from '.';
import { lineasDe, validarPalabras } from './privacidad';

afterEach(() => vi.unstubAllGlobals());

const consumo = {
  ia_habilitada: true, estado: 'activa', motivo: null, aviso_80: false, porcentaje_usado: 12, modelo: 'modelo-falso', mes: '2026-12',
  tope_usd: '5.0000', gastado_usd: '0.0600', reservado_usd: '0.0000', disponible_usd: '4.9400',
};
const campo = () => screen.getByLabelText(/Palabras o frases a ocultar/) as HTMLTextAreaElement;

describe('Ajustes: validación', () => {
  it('recorta, ignora líneas vacías y valida 2–60 caracteres y máximo 100 líneas', () => {
    expect(lineasDe(' ana \n\n  pérez  \n')).toEqual(['ana', 'pérez']);
    expect(validarPalabras(['ab', 'a'.repeat(60)])).toBeNull();
    expect(validarPalabras(['a'])).toMatch(/de 2 a 60/);
    expect(validarPalabras(['a'.repeat(61)])).toMatch(/de 2 a 60/);
    expect(validarPalabras(Array.from({ length: 100 }, (_, i) => `p${i}`))).toBeNull();
    expect(validarPalabras(Array.from({ length: 101 }, (_, i) => `p${i}`))).toBe('Máximo 100 líneas.');
  });
});

describe('Ajustes', () => {
  it('muestra palabras guardadas, apariencia y el estado de IA de solo lectura', async () => {
    simularApi({ 'GET /ajustes/privacidad': { palabras_ocultar: ['pedro', 'gómez'] }, 'GET /ia/consumo': consumo });
    renderizar(<Ajustes />);
    await waitFor(() => expect(campo().value).toBe('pedro\ngómez'));
    expect(screen.getByRole('heading', { name: 'Apariencia' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Estado de la IA' })).toBeInTheDocument();
    expect(await screen.findByText(/modelo-falso/)).toBeInTheDocument();
    expect(screen.getByText(/Solo lectura/)).toBeInTheDocument();
  });

  it('avisa de cambios sin guardar, permite descartarlos y guarda con PUT invalidando previas', async () => {
    const a = simularApi({
      'GET /ajustes/privacidad': { palabras_ocultar: ['pedro'] }, 'GET /ia/consumo': consumo,
      'PUT /ajustes/privacidad': { palabras_ocultar: ['pedro', 'ana'] },
    });
    renderizar(<Ajustes />);
    await waitFor(() => expect(campo().value).toBe('pedro'));
    await userEvent.type(campo(), '{Enter}ana');
    expect(screen.getByText('Hay cambios sin guardar.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Descartar cambios' }));
    expect(campo().value).toBe('pedro');
    await userEvent.type(campo(), '{Enter}  ana  {Enter}');
    const antes = versionPrivacidad();
    await userEvent.click(screen.getByRole('button', { name: 'Guardar' }));
    expect(await screen.findByText('Guardado. Se aplica a los próximos envíos.')).toBeInTheDocument();
    expect(a.de('PUT', '/ajustes/privacidad')[0]?.cuerpo).toEqual({ palabras_ocultar: ['pedro', 'ana'] });
    expect(versionPrivacidad()).not.toBe(antes);
    expect(screen.queryByText('Hay cambios sin guardar.')).toBeNull();
  });

  it('una línea inválida no llama a la API y deja el foco en el campo', async () => {
    const a = simularApi({ 'GET /ajustes/privacidad': { palabras_ocultar: [] }, 'GET /ia/consumo': consumo });
    renderizar(<Ajustes />);
    await waitFor(() => expect(campo()).toBeInTheDocument());
    await userEvent.type(campo(), 'x');
    await userEvent.click(screen.getByRole('button', { name: 'Guardar' }));
    expect(await screen.findByText(/cada línea debe tener de 2 a 60 caracteres/)).toBeInTheDocument();
    expect(campo()).toHaveFocus();
    expect(a.de('PUT', '/ajustes/privacidad')).toHaveLength(0);
  });

  it('error de carga de las palabras con reintento, sin tapar el resto', async () => {
    let falla = true;
    simularApi({ 'GET /ajustes/privacidad': () => (falla ? problema(500, 'x') : { palabras_ocultar: ['ana'] }), 'GET /ia/consumo': consumo });
    renderizar(<Ajustes />);
    const r = await screen.findByRole('button', { name: 'Reintentar' });
    expect(screen.getByRole('heading', { name: 'Apariencia' })).toBeInTheDocument();
    falla = false;
    await userEvent.click(r);
    await waitFor(() => expect(campo().value).toBe('ana'));
  });
});
