# Gestor de finanzas con IA (t2: base de datos, API e importación CSV)

Especificación: `docs/arquitectura.md`. Sin interfaz ni IA todavía.

## Arrancar
```bash
cp .env.example .env && chmod 600 .env   # reemplace cada CAMBIAR_* por un secreto aleatorio
docker compose up -d --build             # db, migración de un solo uso y app en 127.0.0.1:8000
curl http://127.0.0.1:8000/api/v1/salud
docker compose down                      # detener (los datos quedan en el volumen datos_pg)
```
Las escrituras exigen `Origin: http://localhost:8000` (o `127.0.0.1:8000`) y `X-App-Request: 1`; `Host` debe ser `localhost` o `127.0.0.1`. `ENTORNO=desarrollo` habilita `/docs`.

## Probar
Requiere `uv` y Docker (la suite levanta y elimina un PostgreSQL 17 efímero; la primera vez descarga `postgres:17-alpine`).
```bash
uv sync
uv run ruff check .
uv run pytest
```
