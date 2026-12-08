"""Comprobaciones del vigilante de las E2E y de los estáticos con ruta cruda."""

import http.client
from urllib.parse import urlsplit

import pytest

from pruebas.e2e.conftest import nueva_pagina

# ---- el vigilante falla ante casos inyectados

@pytest.fixture
def libre(navegador, servidor_web):
    p = nueva_pagina(navegador)
    p.goto(f"{servidor_web}/cuentas")
    yield p
    p.context.close()


def test_vigilante_acepta_solo_lo_declarado(libre):
    p = libre
    p.vigilante.esperar(404, "GET", "/api/v1/no-existe", 1)
    p.evaluate("fetch('/api/v1/no-existe')")
    p.wait_for_timeout(400)
    p.vigilante.verificar()


@pytest.mark.parametrize("caso", ["http_inesperado", "esperado_ausente", "cantidad_distinta", "consola",
                                  "csp_tras_navegar", "pageerror"])
def test_vigilante_falla_ante_casos_inyectados(libre, caso):
    p, v = libre, libre.vigilante
    if caso == "http_inesperado":
        p.evaluate("fetch('/api/v1/no-existe')")
    elif caso == "esperado_ausente":
        v.esperar(409, "POST", "/api/v1/importaciones", 1)
    elif caso == "cantidad_distinta":
        v.esperar(404, "GET", "/api/v1/no-existe", 1)
        p.evaluate("Promise.all([fetch('/api/v1/no-existe'), fetch('/api/v1/no-existe')])")
    elif caso == "consola":
        p.evaluate("console.error('boom')")
    elif caso == "pageerror":
        p.evaluate("setTimeout(() => { throw new Error('boom') }, 0)")
    else:  # un script en línea viola la CSP; el registro debe sobrevivir a la navegación siguiente
        p.evaluate("""() => { const s = document.createElement('script');
                              s.textContent = 'window.__x = 1'; document.head.append(s); }""")
        p.wait_for_timeout(300)
        p.goto(f"{p.url.rsplit('/', 1)[0]}/categorias")
    p.wait_for_timeout(400)
    with pytest.raises(AssertionError):
        v.verificar()


def test_registro_de_xss_sobrevive_a_la_navegacion(libre):
    p = libre
    p.evaluate("window.__xss_hit(9)")
    p.goto(f"{p.url.rsplit('/', 1)[0]}/categorias")
    p.wait_for_timeout(200)
    assert p.vigilante.xss == ["9"]
    p.vigilante.xss.clear()


# ---- estáticos con ruta cruda (sin normalizar por el cliente)

@pytest.mark.parametrize("ruta", [
    "/static/app/../../app/config.py", "/static/app/%2e%2e/%2e%2e/app/config.py",
    "/static/app/..%2f..%2fapp%2fconfig.py", "/static/app/assets/../../../config.py",
    "/static/app//etc/passwd", "/static/app/..%5c..%5capp%5cconfig.py", "/static/../app/config.py",
])
def test_estaticos_rechazan_path_traversal_crudo(servidor_web, ruta):
    partes = urlsplit(servidor_web)
    conexion = http.client.HTTPConnection("127.0.0.1", partes.port, timeout=5)
    conexion.request("GET", ruta, headers={"Host": "localhost"})
    r = conexion.getresponse()
    cuerpo = r.read().decode(errors="replace")
    conexion.close()
    assert r.status in (400, 404), (ruta, r.status)
    assert "database_url" not in cuerpo and "class Config" not in cuerpo and "root:" not in cuerpo




def test_vigilante_conserva_la_violacion_de_csp_aunque_no_haya_consola(libre):
    """El registro de CSP es independiente del error de consola y sobrevive a la navegación."""
    p, v = libre, libre.vigilante
    p.evaluate("""() => { const s = document.createElement('script');
                          s.textContent = 'window.__x = 1'; document.head.append(s); }""")
    p.wait_for_timeout(300)
    v.problemas.clear()  # se descarta lo que vio la consola: solo queda el registro de CSP
    p.goto(f"{p.url.rsplit('/', 1)[0]}/categorias")
    p.wait_for_timeout(300)
    assert v.problemas == [] and v.csp, v.csp
    with pytest.raises(AssertionError, match="violación de CSP"):
        v.verificar()
