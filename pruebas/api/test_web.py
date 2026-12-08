"""Páginas, estáticos y reglas de seguridad del frontend (sin scripts ni estilos en línea)."""

import hashlib
import re
from pathlib import Path

import pytest

from app.web.rutas import PAGINAS

WEB = Path(__file__).resolve().parents[2] / "app" / "web"
RUTAS = list(PAGINAS)
CHARTJS_SHA256 = "3f288f4f26882c26b58931fb586a9b4f30370b5de38d69dc005b0bd05b08e113"


@pytest.mark.parametrize("ruta", RUTAS)
def test_paginas_html(cliente, ruta):
    r = cliente.get(ruta)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "unsafe-inline" not in csp and "unsafe-eval" not in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert '<html lang="es">' in r.text and r.text.count("<h1>") == 1
    clave = PAGINAS[ruta][0]
    assert f'src="/static/js/{clave}.js"' in r.text


def test_paginas_no_aceptan_host_ajeno(cliente):
    assert cliente.get("/", headers={"Host": "evil.example"}).status_code == 400


def test_estaticos_servidos_y_chartjs_fijado(cliente):
    js = cliente.get("/static/vendor/chartjs/chart.umd.min.js")
    assert js.status_code == 200 and "Chart.js v4.6.2" in js.text
    assert hashlib.sha256(js.content).hexdigest() == CHARTJS_SHA256
    assert "MIT" in cliente.get("/static/vendor/chartjs/LICENSE.md").text
    assert cliente.get("/static/css/app.css").status_code == 200
    assert cliente.get("/static/../config.py").status_code == 404
    assert cliente.get("/static/%2e%2e/config.py").status_code == 404


def test_modulos_js_existen_para_cada_pagina(cliente):
    for clave, _ in PAGINAS.values():
        r = cliente.get(f"/static/js/{clave}.js")
        assert r.status_code == 200, clave
        assert "javascript" in r.headers["content-type"]


def test_sin_cdn_ni_inline_en_plantillas():
    for p in (WEB / "plantillas").glob("*.html"):
        t = p.read_text()
        assert not re.search(r"https?://", t), p.name
        assert not re.search(r"\sstyle\s*=", t), p.name
        assert not re.search(r"\son[a-z]+\s*=", t), p.name
        assert not re.search(r"<script(?![^>]*\ssrc=)", t), p.name
        assert "|safe" not in t and "autoescape false" not in t, p.name


def test_js_sin_innerhtml_ni_eval_ni_cdn_ni_calculo_de_dinero():
    for p in (WEB / "estaticos" / "js").glob("*.js"):
        t = p.read_text()
        for prohibido in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                          "eval(", "new Function", "setAttribute('style'", "https://", "http://",
                          "parseFloat", "toFixed", "reduce("):
            assert prohibido not in t, (p.name, prohibido)


def test_conversion_numerica_solo_para_dibujar():
    # Number() de importes únicamente en graficos.js (dibujo) y en el medidor de progreso.
    for nombre in ("movimientos.js", "presupuestos.js", "crud.js", "cuentas.js", "categorias.js"):
        t = (WEB / "estaticos" / "js" / nombre).read_text()
        assert not re.search(r"Number\([^)]*(importe|gasto|ingreso|presupuesto)", t), nombre


def test_estaticos_se_revalidan_y_la_api_no_se_guarda(cliente):
    r = cliente.get("/static/js/api.js")
    assert r.headers["cache-control"] == "no-cache" and "etag" in r.headers
    assert cliente.get("/static/js/api.js", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert cliente.get("/api/v1/salud").headers["cache-control"] == "no-store"


# --- Interfaz React bajo /nueva (ADR 0002) -----------------------------------------------------
# Se usa un compilado sintético en un directorio temporal: no hace falta Node para estas pruebas.
HASH_JS = "assets/index-abc123.js"


@pytest.fixture
def con_compilado(tmp_path, monkeypatch):
    from app.web import rutas

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><html lang="es"><head><script src="/static/app/tema.js"></script>'
        f'<script type="module" src="/static/app/{HASH_JS}"></script></head>'
        '<body><div id="raiz"></div></body></html>', encoding="utf-8")
    (dist / HASH_JS).write_text("export {};\n")
    (dist / "tema.js").write_text("/* tema */\n")
    (tmp_path / "secreto.txt").write_text("no debe salir")
    monkeypatch.setattr(rutas, "DIST", dist)
    return dist


@pytest.fixture
def cliente_nuevo(limpia, con_compilado):
    from pruebas.conftest import hacer_cliente

    c = hacer_cliente(limpia)
    yield c
    c.__exit__(None, None, None)


@pytest.fixture
def cliente_sin_compilado(limpia, tmp_path, monkeypatch):
    from app.web import rutas
    from pruebas.conftest import hacer_cliente

    monkeypatch.setattr(rutas, "DIST", tmp_path / "no-existe")
    c = hacer_cliente(limpia)
    yield c
    c.__exit__(None, None, None)


def test_rutas_de_la_interfaz_nueva_son_una_lista_explicita():
    from app.web.rutas import RUTAS_INTERFAZ

    assert "/nueva" in RUTAS_INTERFAZ and len(set(RUTAS_INTERFAZ)) == len(RUTAS_INTERFAZ)
    assert all(r == "/nueva" or r.startswith("/nueva/") for r in RUTAS_INTERFAZ)
    assert not any("{" in r or "*" in r for r in RUTAS_INTERFAZ)  # sin comodín ni parámetros


def test_rutas_del_servidor_coinciden_con_las_paginas_del_cliente():
    """Cada página de navegacion.ts debe poder recargarse (F5) y no sobra ninguna ruta."""
    from app.web.rutas import RUTAS_INTERFAZ

    fuente = Path("interfaz/src/components/marco/navegacion.ts").read_text(encoding="utf-8")
    rutas_cliente = re.findall(r"ruta: '(/[^']*)'", fuente)
    assert rutas_cliente, "no se encontraron rutas en navegacion.ts"
    esperadas = {"/nueva" + (r if r != "/" else "") for r in rutas_cliente}
    assert esperadas == set(RUTAS_INTERFAZ)


def test_recursos_compilados_llevan_hash():
    """La caché inmutable de /static/app/assets/ solo es segura si los nombres llevan hash."""
    indice = Path("interfaz/dist/index.html")
    if not indice.is_file():
        pytest.skip("interfaz sin compilar")
    recursos = re.findall(r'(?:src|href)="/static/app/assets/([^"]+)"', indice.read_text(encoding="utf-8"))
    assert recursos
    assert all(re.search(r"-[A-Za-z0-9_-]{8,}\.(?:js|css)$", r) for r in recursos), recursos


def test_nueva_sirve_index_sin_cache_y_con_csp_intacta(cliente_nuevo):
    from app.web.rutas import RUTAS_INTERFAZ

    for ruta in RUTAS_INTERFAZ:
        r = cliente_nuevo.get(ruta)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html"), ruta
        assert r.headers["cache-control"] == "no-cache", ruta
        assert r.headers["content-security-policy"] == CSP_ESPERADA
        assert r.headers["x-content-type-options"] == "nosniff"
        assert 'id="raiz"' in r.text
    assert cliente_nuevo.get("/nueva", headers={"Host": "evil.example"}).status_code == 400


def test_rutas_desconocidas_siguen_en_404_y_api_no_devuelve_html(cliente_nuevo):
    for ruta in ("/nueva/", "/nueva/inexistente", "/nueva/movimientos/x",
                 "/nuevax", "/ajustes", "/api/v1/nueva", "/api/v1/", "/nueva/index.html"):
        r = cliente_nuevo.get(ruta, follow_redirects=False)
        assert r.status_code in (404, 307), (ruta, r.status_code)
        assert "<div" not in r.text, ruta
    r = cliente_nuevo.get("/api/v1/inexistente")
    assert r.status_code == 404 and "html" not in r.headers["content-type"]


def test_estaticos_con_hash_inmutables_y_el_resto_se_revalida(cliente_nuevo):
    r = cliente_nuevo.get(f"/static/app/{HASH_JS}")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert r.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert r.headers["content-security-policy"] == CSP_ESPERADA
    t = cliente_nuevo.get("/static/app/tema.js")
    assert t.status_code == 200 and t.headers["cache-control"] == "no-cache" and "etag" in t.headers
    # un error nunca queda guardado como inmutable
    falta = cliente_nuevo.get("/static/app/assets/no-existe-1234.js")
    assert falta.status_code == 404 and falta.headers["cache-control"] == "no-cache"
    # los estáticos de la interfaz actual no cambian
    assert cliente_nuevo.get("/static/js/api.js").headers["cache-control"] == "no-cache"


def test_estaticos_nuevos_no_permiten_salir_del_directorio(cliente_nuevo):
    for ruta in ("/static/app/../secreto.txt", "/static/app/%2e%2e/secreto.txt",
                 "/static/app/assets/../../secreto.txt", "/static/app/..%2fsecreto.txt",
                 "/static/app/%2e%2e%2fsecreto.txt"):
        r = cliente_nuevo.get(ruta)
        assert r.status_code == 404 and "no debe salir" not in r.text, ruta


def test_interfaz_actual_no_cambia_con_la_nueva_presente(cliente_nuevo):
    r = cliente_nuevo.get("/")
    assert r.status_code == 200 and 'src="/static/js/dashboard.js"' in r.text
    assert r.headers["content-security-policy"] == CSP_ESPERADA
    assert "cache-control" not in r.headers or "immutable" not in r.headers["cache-control"]


def test_sin_compilado_da_motivo_claro_y_no_rompe_lo_demas(cliente_sin_compilado):
    r = cliente_sin_compilado.get("/nueva")
    assert r.status_code == 503 and r.headers["cache-control"] == "no-store"
    assert "npm run build" in r.text and "interfaz/dist" in r.text
    assert r.headers["content-security-policy"] == CSP_ESPERADA
    assert cliente_sin_compilado.get("/static/app/assets/x-1.js").status_code == 404
    assert cliente_sin_compilado.get("/").status_code == 200
    assert cliente_sin_compilado.get("/static/js/api.js").status_code == 200
    assert cliente_sin_compilado.get("/api/v1/salud").status_code == 200


CSP_ESPERADA = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
