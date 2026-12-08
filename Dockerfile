# syntax=docker/dockerfile:1
FROM python:3.14-slim AS construir
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install --no-cache-dir uv==0.13.7
WORKDIR /src
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Node solo al construir la interfaz (ADR 0002): la imagen final no lo contiene. Versión y digest
# fijados (node:26.14.0-slim, LTS); sin .env ni secretos en el contexto (ver .dockerignore).
FROM node:26.14.0-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389 AS interfaz
ENV NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false
WORKDIR /interfaz
COPY interfaz/package.json interfaz/package-lock.json interfaz/.npmrc ./
RUN npm ci --ignore-scripts --no-audit
COPY interfaz/ ./
RUN npm run build

FROM python:3.14-slim
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin gestor
COPY --from=construir /opt/venv /opt/venv
WORKDIR /srv
COPY app ./app
COPY migraciones ./migraciones
COPY alembic.ini ./
COPY --from=interfaz /interfaz/dist ./interfaz/dist
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 10001
EXPOSE 8000
# Escucha en 0.0.0.0 dentro del contenedor; el límite es la publicación 127.0.0.1 de compose.
CMD ["uvicorn", "--factory", "app.main:crear_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
