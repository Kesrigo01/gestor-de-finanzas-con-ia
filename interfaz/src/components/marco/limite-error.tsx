import { Component, type ReactNode } from 'react';
import { EstadoError } from '@/components/ui/estados';

interface Props { children: ReactNode; clave?: string }
interface Estado { fallo: boolean; clave: string | undefined }

/** Límite de error por ruta. «Recargar» recarga la página; no reintenta solo, para no entrar en bucle. */
export class LimiteError extends Component<Props, Estado> {
  override state: Estado = { fallo: false, clave: this.props.clave };

  static getDerivedStateFromError(): Partial<Estado> {
    return { fallo: true };
  }

  static getDerivedStateFromProps(props: Props, estado: Estado): Partial<Estado> | null {
    // al cambiar de ruta se limpia el fallo anterior
    return props.clave !== estado.clave ? { fallo: false, clave: props.clave } : null;
  }

  override componentDidCatch(): void {
    // sin registro en consola: el contenido puede incluir datos financieros
  }

  override render(): ReactNode {
    if (this.state.fallo) {
      return <EstadoError mensaje="Esta pantalla falló al mostrarse. Recargue la página; si sigue igual, vuelva más tarde." onReintentar={() => window.location.reload()} />;
    }
    return this.props.children;
  }
}
