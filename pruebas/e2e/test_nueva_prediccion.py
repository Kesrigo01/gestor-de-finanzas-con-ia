"""Predicción del mes siguiente en el Resumen (t6): generar, cifras del servidor, congelado, avisos,
axe, CSP (lo verifica el `Vigilante`), 360 px y teclado. Datos sintéticos; «hoy» fijo en el servidor."""

import os
import re
from datetime import date
from pathlib import Path

import pytest
from playwright.sync_api import expect

from app.modulos.tablero import servicio as tablero
from pruebas.e2e.test_nueva_resumen import cop

AXE = Path(__file__).resolve().parents[2] / "interfaz" / "node_modules" / "axe-core" / "axe.min.js"
SERIAS = ("serious", "critical")
METODOS = {"promedio_simple": "Promedio simple", "recurrentes_promedio": "Cargos recurrentes y promedio de 3 meses",
           "suavizado_exponencial": "Suavizado exponencial", "suma_categorias": "Suma de las categorías"}


@pytest.fixture(autouse=True)
def _entorno(compilado, monkeypatch):
    carpeta = os.environ.get("GESTOR_INTERFAZ_DIST")
    if carpeta:
        from app.web import rutas

        monkeypatch.setattr(rutas, "DIST", Path(carpeta))
    monkeypatch.setattr(tablero, "hoy", lambda: date(2026, 11, 15))  # mes en curso 2026-11; siguiente 2026-12


@pytest.fixture
def datos(api):
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    cats = {c["nombre"]: c["id"] for c in api.get("/categorias", params={"limite": 200}).json()["items"]}
    for mes, v in (("2026-07", "100000.00"), ("2026-08", "200000.00"), ("2026-09", "300000.00"),
                   ("2026-10", "400000.00")):
        r = api.post("/transacciones", json={
            "cuenta_id": cuenta["id"], "fecha": f"{mes}-28", "importe": f"-{v}",
            "descripcion": f"TIENDA {mes}", "categoria_id": cats["Alimentación"]})
        assert r.status_code == 201, r.text
    return cuenta


def _abrir(p, mes="2026-11"):
    p.goto(f"{p.base}/?mes={mes}")
    p.wait_for_selector("h1")


def _panel(p):
    return p.get_by_role("region", name="Gasto previsto del próximo mes")


def _axe(p):
    p.evaluate(AXE.read_text(encoding="utf-8"))
    return p.evaluate(
        "axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map(v => "
        "({id: v.id, impacto: v.impact, nodos: v.nodes.map(n => n.target.join(' ')).slice(0, 4)})))")


def test_generar_muestra_cada_cifra_del_servidor_y_luego_se_congela(pagina, api, datos, monkeypatch):
    p = pagina
    _abrir(p)
    panel = _panel(p)
    expect(panel.get_by_text("Aún no se generó la previsión de este mes")).to_be_visible()
    panel.get_by_role("button", name="Generar previsión").click()
    expect(panel.get_by_test_id("prediccion-total")).to_be_visible()
    s = api.get("/predicciones/2026-12").json()
    t = s["total"]
    expect(panel.get_by_test_id("prediccion-mes")).to_have_text("Previsión para diciembre de 2026")
    expect(panel.get_by_test_id("prediccion-total")).to_have_text(cop(t["valor"]))
    expect(panel.get_by_test_id("prediccion-rango")).to_contain_text(f"{cop(t['minimo'])} a {cop(t['maximo'])}")
    expect(panel.get_by_test_id("prediccion-metodo")).to_have_text(METODOS[t["metodo"]])
    expect(panel.get_by_test_id("prediccion-historia")).to_have_text(str(t["meses_historia"]))
    expect(panel.get_by_test_id("mae-modelo")).to_have_text(cop(t["mae_modelo"]))
    expect(panel.get_by_test_id("mae-base")).to_have_text(cop(t["mae_base"]))
    assert (t["valor"], t["mae_modelo"], t["mae_base"]) == ("300000.00", "200000.00", "200000.00")
    tabla = panel.get_by_role("table", name="Previsión por categoría")
    fila = tabla.get_by_role("row").filter(has=p.get_by_role("rowheader", name="Alimentación", exact=True))
    c = s["categorias"][0]
    expect(fila).to_contain_text(cop(c["valor"]))
    expect(fila).to_contain_text(f"{cop(c['minimo'])} a {cop(c['maximo'])}")
    expect(panel.get_by_role("button", name="Volver a generar previsión")).to_be_visible()
    # sin previsión congelada todavía: el bloque de real frente a previsto lo explica
    rvp = p.get_by_role("region", name="Real frente a previsto")
    expect(rvp.get_by_text("Aún no hay meses con previsión guardada")).to_be_visible()
    # el mes de la previsión empieza: queda congelada y aparece en real frente a previsto
    monkeypatch.setattr(tablero, "hoy", lambda: date(2026, 12, 3))
    api.post("/transacciones", json={"cuenta_id": datos["id"], "fecha": "2026-12-02", "importe": "-250000.00",
                                     "descripcion": "TIENDA DICIEMBRE"})
    _abrir(p, "2026-12")
    expect(rvp.get_by_test_id("grafico-real-previsto")).to_be_visible()
    fila = rvp.get_by_role("row").filter(has=p.get_by_role("rowheader", name="diciembre de 2026 (en curso)"))
    expect(fila).to_contain_text(cop("250000.00"))
    expect(fila).to_contain_text(cop(t["valor"]))
    expect(fila).to_contain_text(f"{cop(t['minimo'])} a {cop(t['maximo'])}")
    # la tarjeta del mes visto ahora es la de enero de 2027, aún sin generar; la de diciembre queda congelada
    expect(_panel(p).get_by_test_id("prediccion-mes")).to_have_text("Previsión para enero de 2027")
    _abrir(p, "2026-11")
    expect(_panel(p).get_by_text("Congelada: el mes ya empezó")).to_be_visible()
    expect(_panel(p).get_by_role("button", name=re.compile("previsión"))).to_have_count(0)


def test_avisos_visibles_y_sin_historia(pagina, api, datos):
    p = pagina
    api.post("/transacciones", json={"cuenta_id": datos["id"], "fecha": "2026-05-10", "importe": "-1000.00",
                                     "descripcion": "TIENDA MAYO"})  # deja un hueco entre mayo y julio
    _abrir(p)
    panel = _panel(p)
    panel.get_by_role("button", name="Generar previsión").click()
    aviso = panel.get_by_test_id("prediccion-aviso").first
    expect(aviso).to_contain_text("Se excluyeron meses sin movimientos")
    expect(aviso).to_contain_text("2026-06")


def test_sin_historia_avisa_y_no_inventa_cifras(pagina, api):
    p = pagina
    _abrir(p)
    panel = _panel(p)
    panel.get_by_role("button", name="Generar previsión").click()
    expect(panel.get_by_text("Aún no hay un mes completo con movimientos")).to_be_visible()
    expect(panel.get_by_test_id("prediccion-total")).to_have_count(0)


@pytest.mark.parametrize("tema,paleta", [("claro", "mono"), ("oscuro", "ocean")])
def test_axe_sin_violaciones_serias_con_la_prediccion(pagina, api, datos, tema, paleta):
    p = pagina
    p.emulate_media(reduced_motion="reduce")
    p.add_init_script(f"localStorage.setItem('gestor.tema','{tema}');localStorage.setItem('gestor.paleta','{paleta}');")
    api.post("/predicciones/2026-12/generar")
    _abrir(p)
    expect(_panel(p).get_by_test_id("prediccion-total")).to_be_visible()
    p.wait_for_load_state("networkidle")
    p.wait_for_timeout(300)
    assert [v for v in _axe(p) if v["impacto"] in SERIAS] == []


def test_360_px_sin_desborde_y_teclado(pagina, api, datos):
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    p.emulate_media(reduced_motion="reduce")
    api.post("/predicciones/2026-12/generar")
    _abrir(p)
    panel = _panel(p)
    expect(panel.get_by_test_id("prediccion-total")).to_be_visible()
    p.wait_for_timeout(500)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    caja = panel.bounding_box()
    assert caja and caja["x"] >= 0 and caja["x"] + caja["width"] <= 360
    # teclado: el botón de generar se alcanza con Tab, tiene contorno y se activa con Enter
    boton = panel.get_by_role("button", name="Volver a generar previsión")
    boton.scroll_into_view_if_needed()
    for _ in range(80):
        p.keyboard.press("Tab")
        if p.evaluate("document.activeElement && document.activeElement.textContent === 'Volver a generar previsión'"):
            break
    expect(boton).to_be_focused()
    assert p.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none"
    antes = api.get("/predicciones/2026-12").json()["generada_en"]
    p.keyboard.press("Enter")
    expect(p.get_by_role("status").filter(has_text="Previsión de diciembre de 2026 generada.")).to_have_count(1)
    assert api.get("/predicciones/2026-12").json()["generada_en"] != antes
