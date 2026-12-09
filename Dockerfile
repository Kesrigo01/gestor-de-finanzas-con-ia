# syntax=docker/dockerfile:1
FROM python:3.14-slim AS construir
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install --no-cache-dir uv==0.13.7
WORKDIR /src
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Node y pnpm solo al construir la interfaz (ADR 0002): la imagen final no los contiene. Versión y
# digest fijados (node:26.14.0-slim, LTS); sin .env ni secretos en el contexto (ver .dockerignore).
# Node 26 no trae corepack: pnpm se instala del registro de npm con versión exacta y se comprueba el
# sha512 de cada tarball contra los valores fijados aquí (los mismos que registra interfaz/pnpm-lock.yaml
# para packageManager). Sin scripts de instalación: el envoltorio resuelve el binario nativo de la
# plataforma (glibc: amd64 o arm64).
FROM node:26.14.0-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389 AS interfaz
ARG PNPM_VERSION=12.25.1
ARG PNPM_SHA512=sha512-psZ31wNNPXmvE28z2zPNbUEz1z+lZaBr1kqPCW0lN92HoI1o4Y/zd3cf9RwY4uwxvgO0RnDrGeJBiQ6uOu0Bag==
ARG PNPM_EXE_AMD64_SHA512=sha512-Db2T6CtSNO8hjG6FISkOaZ2PW/OpynoXcT+jWEh44xDgSBt68rgbjGIbzjXSKJ+vH2mkoUxaUZCcLLusBVqelw==
ARG PNPM_EXE_ARM64_SHA512=sha512-55Ni6+zebnL2zdvKq23tZCEWbtPSMKeQ1MwJAwqDqS/VjD/Z6hT0BlJSTFvHKUgrWOBxnH501iTIyQgLVD+Cfw==
ENV NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_FUND=false NPM_CONFIG_AUDIT=false \
    NPM_CONFIG_IGNORE_SCRIPTS=true CI=true
RUN set -eux; \
    case "$(dpkg --print-architecture)" in \
      amd64) exe=@pnpm/exe.linux-x64; exe_sha="$PNPM_EXE_AMD64_SHA512" ;; \
      arm64) exe=@pnpm/exe.linux-arm64; exe_sha="$PNPM_EXE_ARM64_SHA512" ;; \
      *) echo "arquitectura no admitida" >&2; exit 1 ;; \
    esac; \
    mkdir /tmp/pnpm; cd /tmp/pnpm; \
    npm pack --silent "pnpm@${PNPM_VERSION}" "${exe}@${PNPM_VERSION}"; \
    comprobar() { \
      calc="sha512-$(node -e 'process.stdout.write(require("crypto").createHash("sha512").update(require("fs").readFileSync(process.argv[1])).digest("base64"))' "$1")"; \
      [ "$calc" = "$2" ] || { echo "integridad incorrecta en $1" >&2; exit 1; }; \
    }; \
    comprobar "pnpm-${PNPM_VERSION}.tgz" "$PNPM_SHA512"; \
    comprobar pnpm-exe.linux-*-"${PNPM_VERSION}".tgz "$exe_sha"; \
    npm install -g --omit=optional "./pnpm-${PNPM_VERSION}.tgz" ./pnpm-exe.linux-*.tgz; \
    cd /; rm -rf /tmp/pnpm ~/.npm; \
    test "$(pnpm --version)" = "${PNPM_VERSION}"
WORKDIR /interfaz
COPY interfaz/package.json interfaz/pnpm-lock.yaml interfaz/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile --ignore-scripts
COPY interfaz/ ./
RUN pnpm run build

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
