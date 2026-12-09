import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import '@/estilos/globals.css';
import { ProveedorToast } from '@/components/ui/toast';
import { ProveedorMovimiento } from '@/lib/movimiento';
import { Rutas } from './rutas';

const raiz = document.getElementById('raiz');
if (!raiz) throw new Error('Falta el elemento #raiz');

createRoot(raiz).render(
  <StrictMode>
    <ProveedorMovimiento>
      <ProveedorToast>
        <BrowserRouter>
          <Rutas />
        </BrowserRouter>
      </ProveedorToast>
    </ProveedorMovimiento>
  </StrictMode>,
);
