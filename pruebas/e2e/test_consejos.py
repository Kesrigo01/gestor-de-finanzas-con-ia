"""E2E de /consejos: cifras exactas y evidencia visible, descarte, aprobación previa de la IA (proveedor
falso), axe, CSP, 360 px y teclado. Datos sintéticos; nunca el proveedor real."""

import json
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from pruebas.api.helpers_t5 import redactor
from pruebas.e2e.ayudas import sembrar_cuenta_y_perfil
from pruebas.e2e.test_nueva_comunes import AXE, SERIAS

MES = "2026-10"
PLANTILLA = "Su gasto en {{categoria}} de {{mes}} fue {{gasto}}, sobre el promedio de {{promedio}}; conviene vigilarlo."


@pytest.fixture(autouse=True)
def _compilado_temporal(compilado, monkeypatch):
    destino = os.environ.get("INTERFAZ_DIST")
    if destino:
        from app.web import rutas

        monkeypatch.setattr(rutas, "DIST", Path(destino))


def _sembrar(api):
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    cat = next(c for c in api.get("/categorias", params={"limite": 200}).json()["items"]
               if c["nombre"] == "Alimentación")

    def tx(fecha, importe, desc):
        r = api.post("/transacciones", json={"cuenta_id": cuenta["id"], "fecha": fecha, "importe": importe,
                                              "descripcion": desc, "categoria_id": cat["id"]})
        assert r.status_code == 201, r.text
        return r.json()

    for f, d in (("2026-07-10", "MERCADO UNO"), ("2026-08-12", "MERCADO DOS"), ("2026-09-14", "MERCADO TRES")):
        tx(f, "-250000.00", d)
    gasto = tx("2026-10-09", "-300000.00", "MERCADO CUATRO")
    api.post("/transacciones", json={"cuenta_id": cuenta["id"], "fecha": "2026-10-02", "importe": "3000000.00",
                                      "descripcion": "PAGO NOMINA EMPRESA SA"})
    return gasto["id"]


def _ir(p, mes=MES):
    p.goto(f"{p.base}/consejos?mes={mes}")
    expect(p.get_by_role("heading", level=1)).to_be_visible()
    expect(p.get_by_test_id("resumen-cifras")).to_be_visible()
    p.wait_for_load_state("networkidle")


def _axe(p):
    p.evaluate(AXE.read_text(encoding="utf-8"))
    v = p.evaluate("axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map(v => "
                   "({id: v.id, impacto: v.impact, nodos: v.nodes.map(n => n.target.join(' ')).slice(0, 4)})))")
    return [x for x in v if x["impacto"] in SERIAS]


def test_resumen_y_consejo_sin_ia_con_cifras_exactas_y_evidencia_visible(pagina, api):
    p = pagina
    gasto_id = _sembrar(api)
    _ir(p)
    cifras = p.get_by_test_id("resumen-cifras")
    expect(cifras).to_contain_text("$ 3.000.000")
    expect(cifras).to_contain_text("$ 300.000")
    expect(cifras).to_contain_text("$ 2.700.000")
    p.get_by_role("button", name="Generar resumen sin IA").click()
    texto = p.get_by_test_id("resumen-texto")
    expect(texto).to_contain_text("octubre de 2026")
    expect(texto).to_contain_text("$ 300.000")
    expect(texto).to_contain_text("Alimentación")
    p.get_by_role("button", name="Generar consejos sin IA").click()
    ev = p.get_by_test_id("evidencia")
    expect(ev).to_be_visible()
    for esperado in ("$ 300.000", "$ 250.000", "$ 50.000", "120,0", "gasto del mes >= 120 % del promedio", gasto_id):
        expect(ev).to_contain_text(esperado)
    expect(p.get_by_role("list", name="Consejos del mes")).to_contain_text("Alimentación")
    # descartar y restaurar
    p.get_by_role("button", name=re.compile("Descartar el consejo")).click()
    expect(p.get_by_role("button", name=re.compile("Restaurar el consejo"))).to_be_visible()
    p.get_by_role("button", name=re.compile("Restaurar el consejo")).click()
    expect(p.get_by_role("button", name=re.compile("Descartar el consejo"))).to_be_visible()
    # el panel de la pantalla Resumen muestra lo guardado
    p.goto(f"{p.base}/?mes={MES}")
    expect(p.get_by_test_id("panel-resumen-texto")).to_contain_text("$ 300.000")
    expect(p.get_by_test_id("panel-consejos-n")).to_have_text("1 consejo activo.")


def test_axe_csp_y_360_en_la_pagina_con_datos_y_previa_abierta(pagina, api):
    p = pagina
    _sembrar(api)
    p.emulate_media(reduced_motion="reduce")
    _ir(p)
    p.get_by_role("button", name="Generar consejos sin IA").click()
    expect(p.get_by_test_id("evidencia")).to_be_visible()
    p.get_by_role("button", name="Revisar envío a la IA (resumen)").click()
    expect(p.get_by_role("region", name="Previa del envío a la IA: resumen")).to_be_visible()
    for tema, paleta in (("claro", "mono"), ("oscuro", "ocean")):
        p.evaluate(f"localStorage.setItem('gestor.tema','{tema}');localStorage.setItem('gestor.paleta','{paleta}')")
        p.reload()
        expect(p.get_by_test_id("resumen-cifras")).to_be_visible()
        p.wait_for_timeout(400)
        assert _axe(p) == []
    p.set_viewport_size({"width": 360, "height": 740})
    p.wait_for_timeout(300)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), p.evaluate(
        "[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1)"
        ".slice(0, 5).map(e => e.tagName + '.' + e.className)")
    assert p.vigilante.csp == [] and p.vigilante.problemas == []


def test_con_ia_nada_sale_sin_aprobar_y_sale_exactamente_lo_mostrado(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    _sembrar(api_ia)
    ia_falsa.por_defecto = redactor(PLANTILLA)
    _ir(p)
    p.get_by_role("button", name="Revisar envío a la IA (consejos)").click()
    region = p.get_by_role("region", name="Previa del envío a la IA: consejos")
    entrada = region.get_by_test_id("previa-entrada")
    expect(entrada).to_be_visible()
    mostrado = json.loads(entrada.text_content())
    assert not re.search(r"\d", re.sub(r"cat_\d", "", json.dumps(mostrado)))  # sin importes ni fechas
    casilla = region.get_by_role("checkbox", name=re.compile("Apruebo enviar exactamente esto"))
    enviar = region.get_by_role("button", name="Enviar y generar consejos con IA")
    expect(casilla).not_to_be_checked()
    expect(enviar).to_be_disabled()
    assert ia_falsa.solicitudes == []
    casilla.check()
    enviar.click()
    expect(p.get_by_text("La IA redactó el texto con lo que usted aprobó.")).to_be_visible()
    assert len(ia_falsa.solicitudes) == 1
    assert json.loads(ia_falsa.solicitudes[0].usuario) == mostrado
    lista = p.get_by_role("list", name="Consejos del mes")
    expect(lista).to_contain_text("Su gasto en Alimentación de octubre de 2026 fue $ 300.000")
    expect(lista).to_contain_text("Redactado con IA")


def test_ia_apagada_la_previa_lo_dice_y_se_puede_generar_con_plantilla(pagina, api):
    p = pagina
    _sembrar(api)
    _ir(p)
    p.get_by_role("button", name="Revisar envío a la IA (resumen)").click()
    expect(p.get_by_text(re.compile("Para usarla, ponga IA_HABILITADA"))).to_be_visible()
    expect(p.get_by_role("button", name=re.compile("Enviar y generar"))).to_have_count(0)


def test_mes_en_curso_no_ofrece_consejos(pagina, api):
    from app.modulos.tablero.servicio import hoy

    p = pagina
    _sembrar(api)
    p.goto(f"{p.base}/consejos?mes={hoy().strftime('%Y-%m')}")
    expect(p.get_by_text("solo para meses completos").first).to_be_visible()
    expect(p.get_by_role("button", name="Generar consejos sin IA")).to_have_count(0)


def test_teclado_llega_a_los_controles_de_la_pagina(pagina_ia, api_ia):
    p = pagina_ia
    _sembrar(api_ia)
    _ir(p)
    p.get_by_role("button", name="Generar consejos sin IA").click()
    expect(p.get_by_test_id("evidencia")).to_be_visible()
    p.get_by_role("button", name="Revisar envío a la IA (consejos)").focus()
    p.keyboard.press("Enter")
    casilla = p.get_by_role("checkbox", name=re.compile("Apruebo enviar"))
    expect(casilla).to_be_visible()
    casilla.focus()
    p.keyboard.press("Space")
    expect(casilla).to_be_checked()
    p.keyboard.press("Tab")
    expect(p.get_by_role("button", name="Enviar y generar consejos con IA")).to_be_focused()


def test_consejos_esta_en_las_pestanas_y_el_dock_y_cabe_a_360_px(pagina, api):
    p = pagina
    _sembrar(api)
    _ir(p)
    principal = p.get_by_role("navigation", name="Principal")
    expect(principal.get_by_role("link", name="Consejos")).to_have_attribute("aria-current", "page")
    p.set_viewport_size({"width": 360, "height": 740})
    dock = p.get_by_role("navigation", name="Herramientas")
    enlace = dock.get_by_role("link", name="Consejos")
    expect(enlace).to_be_visible()
    expect(enlace).to_have_attribute("aria-current", "page")
    caja = enlace.bounding_box()
    assert caja["width"] >= 40 and caja["height"] >= 40
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    marco = dock.bounding_box()
    assert marco["x"] >= 0 and marco["x"] + marco["width"] <= 360
    # desde otra página se llega con un toque y con teclado
    p.goto(f"{p.base}/movimientos")
    expect(p.get_by_role("heading", level=1)).to_be_visible()
    dock.get_by_role("link", name="Consejos").focus()
    p.keyboard.press("Enter")
    expect(p).to_have_url(re.compile(r"/consejos$"))
