"""E2E con Playwright (Chromium sin interfaz) contra la app real y PostgreSQL efímero."""

import socket
import threading
import time
from urllib.parse import urlsplit

import httpx
import pytest
import uvicorn

pytest.importorskip("playwright.sync_api", reason="playwright no está instalado: ejecute `uv sync`")

from app.config import Config  # noqa: E402
from app.main import crear_app  # noqa: E402

SIN_CHROMIUM = "Chromium de Playwright no instalado: ejecute `uv run playwright install chromium`"


def exigir_compilado() -> None:
    """La interfaz React exige su compilado: falla con un motivo claro (no se omite en silencio)."""
    from app.web import rutas

    if not rutas.interfaz_disponible():
        pytest.fail(
            f"Falta el compilado de la interfaz ({rutas.DIST}). Ejecute `pnpm install --frozen-lockfile && pnpm run build` "
            "en interfaz/ antes de las pruebas de navegador.", pytrace=False)


@pytest.fixture
def compilado():
    exigir_compilado()


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _servidor(limpia, proveedor_ia=None, **extra):
    puerto = _puerto_libre()
    config = Config(
        database_url=limpia["url_app"], entorno="produccion",
        origenes_permitidos=f"http://localhost:{puerto},http://127.0.0.1:{puerto}", **extra,
    )
    servidor = uvicorn.Server(uvicorn.Config(
        crear_app(config, proveedor_ia), host="127.0.0.1", port=puerto, log_level="warning",
        access_log=False))
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    limite = time.time() + 15
    while not servidor.started:
        assert time.time() < limite, "el servidor no arrancó"
        time.sleep(0.05)
    yield f"http://localhost:{puerto}"
    servidor.should_exit = True
    hilo.join(timeout=10)


@pytest.fixture
def servidor_web(limpia):
    yield from _servidor(limpia)


@pytest.fixture
def servidor_web_ia(limpia, ia_falsa):
    """Servidor con la IA habilitada y el proveedor falso (nunca el real)."""
    yield from _servidor(limpia, ia_falsa, ia_habilitada=True, ia_espera_reintento_segundos=0)


@pytest.fixture
def api_ia(servidor_web_ia):
    c = httpx.Client(base_url=f"{servidor_web_ia}/api/v1",
                     headers={"Origin": servidor_web_ia, "X-App-Request": "1"})
    yield c
    c.close()


@pytest.fixture
def pagina_ia(navegador, servidor_web_ia):
    p = nueva_pagina(navegador)
    p.base = servidor_web_ia
    yield p
    contexto = p.context
    try:
        p.vigilante.verificar()
    finally:
        contexto.close()


@pytest.fixture
def api(servidor_web):
    """Cliente HTTP para sembrar datos sintéticos sin pasar por el navegador."""
    c = httpx.Client(base_url=f"{servidor_web}/api/v1",
                     headers={"Origin": servidor_web, "X-App-Request": "1"})
    yield c
    c.close()


@pytest.fixture(scope="session")
def navegador():
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as p:
        try:
            nav = p.chromium.launch()
        except Error as e:
            pytest.skip(f"{SIN_CHROMIUM} ({str(e).splitlines()[0]})")
        yield nav
        nav.close()


class Vigilante:
    """Falla ante cualquier error de consola, de página, de red o de CSP no esperado.

    Los 4xx/5xx esperados se declaran por método, ruta y cantidad exacta con `esperar`. Los
    registros de XSS y de CSP sobreviven a las navegaciones (se envían a Python al ocurrir).
    """

    def __init__(self, pagina):
        self.problemas: list[str] = []
        self.respuestas: list[tuple[int, str, str]] = []
        self.esperadas: list[dict] = []
        self.xss: list[str] = []
        self.csp: list[str] = []
        pagina.expose_function("__registrar_xss", lambda x: self.xss.append(str(x)))
        pagina.expose_function("__registrar_csp", lambda x: self.csp.append(str(x)))
        pagina.add_init_script(
            "window.__xss_hit = (...a) => window.__registrar_xss(a.join(','));"
            "document.addEventListener('securitypolicyviolation',"
            " e => window.__registrar_csp(e.violatedDirective + ' ' + e.blockedURI));"
        )
        pagina.on("console", self._consola)
        pagina.on("pageerror", lambda e: self.problemas.append(f"pageerror: {e}"))
        pagina.on("requestfailed", lambda r: self.problemas.append(f"red: {r.url} {r.failure}"))
        pagina.on("response", self._respuesta)

    def _consola(self, m):
        # «Failed to load resource» lo cubre el registro de respuestas, que sí distingue la URL.
        if m.type in ("error", "warning") and "Failed to load resource" not in m.text:
            self.problemas.append(f"consola {m.type}: {m.text}")

    def _respuesta(self, r):
        if r.status >= 400:
            self.respuestas.append((r.status, r.request.method, urlsplit(r.url).path))

    def esperar(self, estado: int, metodo: str, ruta: str, veces: int = 1) -> None:
        self.esperadas.append({"estado": estado, "metodo": metodo, "ruta": ruta, "veces": veces})

    def verificar(self) -> None:
        errores = list(self.problemas)
        errores += [f"violación de CSP: {v}" for v in self.csp]
        vistas = list(self.respuestas)
        for e in self.esperadas:
            clave = (e["estado"], e["metodo"], e["ruta"])
            n = vistas.count(clave)
            if n != e["veces"]:
                errores.append(f"se esperaban {e['veces']} respuesta(s) {clave} y hubo {n}")
            vistas = [v for v in vistas if v != clave]
        errores += [f"respuesta HTTP inesperada: {v}" for v in vistas]
        assert not errores, errores


def nueva_pagina(navegador, ancho=1280, alto=900):
    contexto = navegador.new_context(locale="es-CO", timezone_id="America/Bogota",
                                     viewport={"width": ancho, "height": alto})
    p = contexto.new_page()
    p.vigilante = Vigilante(p)
    p.esperar = p.vigilante.esperar
    return p


@pytest.fixture
def pagina(navegador, servidor_web):
    p = nueva_pagina(navegador)
    p.base = servidor_web
    yield p
    contexto = p.context
    try:
        p.vigilante.verificar()
    finally:
        contexto.close()
