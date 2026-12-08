# Gestor de finanzas con IA (t2: API e importación CSV; t3: dashboard y gráficos)

Especificación: `docs/arquitectura.md`. Sin clasificación, IA, resúmenes, consejos ni previsión todavía: esas tarjetas muestran «Sin datos».

## Arrancar
```bash
cp .env.example .env && chmod 600 .env   # reemplace cada CAMBIAR_* por un secreto aleatorio
docker compose up -d --build             # db, migración de un solo uso y app en 127.0.0.1:8000
curl http://127.0.0.1:8000/api/v1/salud
docker compose down                      # detener (los datos quedan en el volumen datos_pg)
```
Las escrituras exigen `Origin: http://localhost:8000` (o `127.0.0.1:8000`) y `X-App-Request: 1`; `Host` debe ser `localhost` o `127.0.0.1`. `ENTORNO=desarrollo` habilita `/docs`.

## Abrir el dashboard
Con la aplicación en marcha, abra <http://localhost:8000/> (también `127.0.0.1:8000`). Pantallas: resumen del mes (`/`), movimientos, cuentas, categorías, presupuestos e importación (`/importar`). Flujo recomendado: crear una cuenta, importar un CSV con el asistente (crea el perfil a partir de su archivo; no hay perfiles predefinidos) y volver al resumen.
La interfaz es Jinja2 + JavaScript nativo (módulos ES) y Chart.js 4.6.2 servido localmente desde `app/web/estaticos/vendor/` (versión, origen y SHA-256 en `VERSIONES.md`). No usa CDN ni npm.

## Probar
Requiere `uv` y Docker (la suite levanta y elimina un PostgreSQL 17 efímero; la primera vez descarga `postgres:17-alpine`).
```bash
uv sync
uv run ruff check .
uv run pytest
```

### Pruebas E2E (Playwright)
Usan Chromium sin interfaz contra la app real y un PostgreSQL efímero (solo datos sintéticos). La primera vez descargue el navegador en su carpeta de usuario:
```bash
uv run playwright install chromium
uv run pytest pruebas/e2e                       # solo E2E
CAPTURAS_DIR=/ruta/capturas uv run pytest pruebas/e2e   # además guarda capturas (escritorio y 360 px)
```
`uv run pytest` ejecuta todo (unitarias, integración, API y E2E).
