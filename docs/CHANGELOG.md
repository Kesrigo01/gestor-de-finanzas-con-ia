# Changelog

Formato según [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Sin publicar]

### 2026-12-08 · t8 interfaz React

#### Añadido
- Interfaz en React 19, TypeScript, Vite 8, Tailwind 4, react-router, motion y lucide-react (`interfaz/`), derivada del componente Corbel (MIT; autoría en cabeceras y en `interfaz/LICENCIAS.md`).
- Las páginas de siempre sirven la interfaz React; `/nueva/*` redirige con 308 y `/privacidad` a `/ajustes`. Sin compilado, responden 503 con un mensaje claro.
- Tablero: `GET /dashboard` devuelve reparto por categoría; nuevo `GET /graficos/calendario`; `GET /graficos/evolucion` devuelve `promedios` (los meses con solo transferencias no cuentan).
- Pruebas de la interfaz (`npm run check`: lint, tipos, vitest, contraste, tipos OpenAPI y compilado) y E2E con axe, CSP, 360 px y teclado.
- Docker: etapa Node para compilar la interfaz; la imagen final no contiene Node.

#### Cambiado
- Presupuesto 0 significa «sin tope».
- El medidor de presupuesto se muestra como «Presupuesto usado».
- Decisión de arquitectura: [ADR 0002](adr/0002-interfaz-react.md).

#### Eliminado
- Interfaz Jinja2 y JavaScript nativo (`app/web/plantillas`, `app/web/estaticos`), Chart.js 4.6.2 y la dependencia Jinja2.
