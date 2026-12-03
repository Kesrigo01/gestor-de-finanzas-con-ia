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
