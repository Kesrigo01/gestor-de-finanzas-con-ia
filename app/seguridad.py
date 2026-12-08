"""Middlewares de seguridad local (arquitectura §10): escrituras, límites, cabeceras, logs."""

import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errores import problema

METODOS_ESCRITURA = {"POST", "PUT", "PATCH", "DELETE"}
registro = logging.getLogger("gestor.acceso")

CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


def _cabecera(scope: Scope, nombre: bytes) -> str | None:
    for k, v in scope["headers"]:
        if k == nombre:
            return v.decode("latin-1")
    return None


class ProtegerEscrituras:
    """Origin exacto + X-App-Request en toda escritura, y límites de tamaño del cuerpo."""

    def __init__(self, app: ASGIApp, origenes: set[str], archivo_max: int, json_max: int):
        self.app, self.origenes = app, origenes
        self.max_multipart = archivo_max + 64 * 1024  # sobrecarga de los campos multipart
        self.max_json = json_max

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] not in METODOS_ESCRITURA:
            return await self.app(scope, receive, send)
        if _cabecera(scope, b"origin") not in self.origenes:
            r = problema(403, "origen_no_permitido", "Origen no permitido")
            return await r(scope, receive, send)
        if _cabecera(scope, b"x-app-request") != "1":
            r = problema(403, "cabecera_requerida", "Falta la cabecera X-App-Request")
            return await r(scope, receive, send)
        longitud = _cabecera(scope, b"content-length")
        if longitud is None and _cabecera(scope, b"transfer-encoding"):
            r = problema(411, "longitud_requerida", "Se requiere Content-Length")
            return await r(scope, receive, send)
        tipo = (_cabecera(scope, b"content-type") or "").lower()
        limite = self.max_multipart if tipo.startswith("multipart/form-data") else self.max_json
        try:
            demasiado = longitud is not None and int(longitud) > limite
        except ValueError:
            demasiado = True
        if demasiado:
            r = problema(413, "cuerpo_demasiado_grande", "El cuerpo supera el límite permitido")
            return await r(scope, receive, send)
        await self.app(scope, receive, send)


class CabecerasSeguras:
    def __init__(self, app: ASGIApp, omitir_csp: tuple[str, ...] = ()):
        self.app, self.omitir_csp = app, omitir_csp

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        ruta = scope["path"]

        async def enviar(mensaje: Message):
            if mensaje["type"] == "http.response.start":
                cab = mensaje.setdefault("headers", [])
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                ]
                if not ruta.startswith(self.omitir_csp):
                    extra.append((b"content-security-policy", CSP.encode()))
                if ruta.startswith("/api/"):
                    extra.append((b"cache-control", b"no-store"))
                elif ruta.startswith("/static/"):
                    cab[:] = [h for h in cab if h[0].lower() != b"cache-control"]
                    if ruta.startswith("/static/app/assets/") and mensaje["status"] in (200, 304):
                        # Archivos con hash en el nombre: el contenido de una URL nunca cambia.
                        extra.append((b"cache-control", b"public, max-age=31536000, immutable"))
                    else:
                        # Revalida siempre (ETag): una actualización de la interfaz no queda en caché.
                        extra.append((b"cache-control", b"no-cache"))
                cab.extend(extra)
            await send(mensaje)

        await self.app(scope, receive, enviar)


class RegistroAcceso:
    """Registra método, ruta (sin query), estado y duración. Nunca cuerpos ni parámetros."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        inicio, estado = time.perf_counter(), 0

        async def enviar(mensaje: Message):
            nonlocal estado
            if mensaje["type"] == "http.response.start":
                estado = mensaje["status"]
            await send(mensaje)

        try:
            await self.app(scope, receive, enviar)
        finally:
            registro.info(
                "%s %s %s %.0fms", scope["method"], scope["path"], estado,
                (time.perf_counter() - inicio) * 1000,
            )


class CapturarErrores:
    """Convierte un fallo no controlado en un 500 problem+json que atraviesa las cabeceras
    de seguridad y el registro de acceso. Registra solo el tipo de excepción: nunca su mensaje
    ni la traza, que podrían contener descripciones o importes."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        iniciada = False

        async def enviar(mensaje: Message):
            nonlocal iniciada
            if mensaje["type"] == "http.response.start":
                iniciada = True
            await send(mensaje)

        try:
            await self.app(scope, receive, enviar)
        except Exception as e:
            registro.error("error interno no controlado (%s)", type(e).__name__)
            if iniciada:
                raise
            r = problema(500, "error_interno", "Error interno")
            await r(scope, receive, send)
