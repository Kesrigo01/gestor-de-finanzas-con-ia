import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter, Route, Routes } from 'react-router';
import '@/estilos/globals.css';
import { Marco } from '@/components/marco/marco';
import { ProveedorToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';
import Tablero from './Tablero';

const raiz = document.getElementById('raiz');
if (!raiz) throw new Error('Falta el elemento #raiz');
const q = new URLSearchParams(window.location.search);
const estado = (['listo', 'carga', 'vacio', 'error', 'nodisp'] as const).find((e) => e === q.get('estado')) ?? 'listo';

createRoot(raiz).render(
  <StrictMode>
    <ProveedorMovimiento>
      <ProveedorToast>
        <MemoryRouter>
          <Routes>
            <Route element={<Marco />}>
              <Route path="/" element={<Tablero estado={estado} excedido={q.get('excedido') === '1'} />} />
              <Route path="*" element={<p className="p-4">Solo la ruta / existe en la muestra.</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </ProveedorToast>
    </ProveedorMovimiento>
  </StrictMode>,
);
