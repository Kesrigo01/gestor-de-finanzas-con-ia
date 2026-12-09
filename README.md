# Gestor de finanzas con IA (MVP: t2 a t8)

Especificación: `docs/arquitectura.md`. Diseño de la interfaz: `docs/diseno-visual.md`; decisión: `docs/adr/0002-interfaz-react.md`. Sin resúmenes, consejos ni previsión todavía: esas tarjetas muestran «Sin datos».

## Stack
- Servidor: Python 3.14, FastAPI, SQLAlchemy 2, PostgreSQL 17, Docker Compose.
- Interfaz (`interfaz/`): React 19, TypeScript 6, Vite 8, Tailwind 4, react-router, motion y lucide-react. Derivada del componente Corbel (21st.dev, Code and Chill, MIT; avisos en `interfaz/LICENCIAS.md`).
- La interfaz se compila a `interfaz/dist`; FastAPI la sirve. No usa CDN.

## Arrancar
```bash
cp .env.example .env && chmod 600 .env   # reemplace cada CAMBIAR_* por un secreto aleatorio
docker compose up -d --build             # db, migración de un solo uso y app en 127.0.0.1:8000
curl http://127.0.0.1:8000/api/v1/salud
docker compose down                      # detener (los datos quedan en el volumen datos_pg)
```
Las escrituras exigen `Origin: http://localhost:8000` (o `127.0.0.1:8000`) y `X-App-Request: 1`; `Host` debe ser `localhost` o `127.0.0.1`. `ENTORNO=desarrollo` habilita `/docs`.

## Despliegue
- `docker compose up -d --build` construye la interfaz en una etapa Node (`node:26.14.0-slim`, digest fijado; pnpm 12.25.1 con integridad comprobada). La imagen final no contiene Node, pnpm ni `node_modules`, y corre como usuario 10001 con sistema de archivos de solo lectura.
- Sin compilado, la API arranca igual, pero las páginas responden 503 con un mensaje claro.

## Abrir la aplicación
Abra <http://localhost:8000/> (también `127.0.0.1:8000`). Pantallas: resumen del mes (`/`), `/movimientos`, `/presupuestos`, `/importar`, `/cuentas`, `/categorias`, `/reglas`, `/clasificacion`, `/consejos` (resumen escrito y consejos de ahorro, con la previa de lo que iría a la IA) y `/ajustes` (incluye la privacidad). `/nueva/*` redirige a la ruta equivalente (308) y `/privacidad` a `/ajustes`.
Flujo recomendado: crear una cuenta, importar un CSV con el asistente (crea el perfil a partir de su archivo; no hay perfiles predefinidos) y volver al resumen.

## Desarrollar la interfaz
Requiere Node 22.22.2 o posterior y pnpm 12.25.1 (`packageManager` en `interfaz/package.json`).
```bash
cd interfaz
pnpm install --frozen-lockfile   # sin scripts de instalación (ver interfaz/pnpm-workspace.yaml)
pnpm run build        # tsc + vite build → interfaz/dist (lo que sirve la app)
pnpm run dev          # Vite con recarga, en /static/app/; sin proxy a la API
pnpm run muestra      # compila una muestra con datos ficticios en dist-muestra/
```
Para ver datos reales, compile con `pnpm run build` y arranque la aplicación; `pnpm run dev` no conecta con la API.

## Probar
Requiere `uv` y Docker (la suite levanta y elimina un PostgreSQL 17 efímero; la primera vez descarga `postgres:17-alpine`).
```bash
uv sync
uv run ruff check .
uv run pytest
```

### Interfaz
```bash
cd interfaz
pnpm run check        # lint, tipos, vitest, contraste (8 combinaciones tema×paleta), tipos OpenAPI y compilado
```

### Pruebas E2E (Playwright)
Usan Chromium sin interfaz contra la app real y un PostgreSQL efímero (solo datos sintéticos). Exigen `interfaz/dist` compilado. Comprueban axe, CSP, 360 px y teclado. La primera vez descargue el navegador en su carpeta de usuario:
```bash
uv run playwright install chromium
uv run pytest pruebas/e2e                       # solo E2E
CAPTURAS_DIR=/ruta/capturas uv run pytest pruebas/e2e   # además guarda capturas (escritorio y 360 px)
```
`uv run pytest` ejecuta todo (unitarias, integración, API y E2E).
