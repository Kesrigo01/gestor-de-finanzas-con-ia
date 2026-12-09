"""Paso 11: comprobaciones comunes a todas las pantallas de /nueva.

axe sin violaciones serias o críticas (en dos combinaciones de tema y paleta, y con la hoja abierta), sin
violaciones de CSP ni errores de consola (lo verifica además el `Vigilante` al cerrar), 360 px sin
desplazamiento horizontal y recorrido completo con teclado. Datos sintéticos.
"""

import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from pruebas.e2e.ayudas import manual, sembrar_cuenta_y_perfil

RUTAS = ["", "/movimientos", "/presupuestos", "/importar", "/cuentas", "/categorias", "/reglas",
         "/clasificacion", "/consejos", "/ajustes"]
COMBINACIONES = [("claro", "mono"), ("oscuro", "ocean")]
AXE = Path(__file__).resolve().parents[2] / "interfaz" / "node_modules" / "axe-core" / "axe.min.js"
SERIAS = ("serious", "critical")


@pytest.fixture(autouse=True)
def _compilado_temporal(compilado, monkeypatch):
    destino = os.environ.get("INTERFAZ_DIST")
    if destino:
        from app.web import rutas

        monkeypatch.setattr(rutas, "DIST", Path(destino))


@pytest.fixture
def datos(api):
    """Una cuenta con movimientos, una categoría, una regla y un presupuesto: ninguna pantalla vacía."""
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    cat = next(c for c in api.get("/categorias", params={"limite": 200}).json()["items"]
               if c["nombre"] == "Alimentación")
    manual(api, cuenta, "2026-03-03", "-8500.50", "COMPRA CAFE CENTRAL")
    manual(api, cuenta, "2026-03-04", "-20000.00", "COMPRA LIBRERIA")
    manual(api, cuenta, "2026-03-02", "3000000.00", "PAGO NOMINA EMPRESA SA")
    api.post("/reglas", json={"patron": "cafe", "tipo_patron": "contiene", "categoria_id": cat["id"],
                              "prioridad": 100, "aplicar_pendientes": False})
    assert api.put(f"/presupuestos/{cat['id']}/2026-03", json={"importe": "10000.00"}).status_code == 200
    return cuenta


def _ir(p, ruta):
    p.goto(f"{p.base}{ruta}")
    expect(p.get_by_role("heading", level=1)).to_be_visible()
    p.wait_for_load_state("networkidle")
    p.wait_for_timeout(300)


def _axe(p):
    p.evaluate(AXE.read_text(encoding="utf-8"))  # evaluate, no un <script> insertado: respeta la CSP
    return p.evaluate(
        "axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map(v => "
        "({id: v.id, impacto: v.impact, nodos: v.nodes.map(n => n.target.join(' ')).slice(0, 4)})))")


def _graves(violaciones):
    return [v for v in violaciones if v["impacto"] in SERIAS]


@pytest.mark.parametrize("tema,paleta", COMBINACIONES)
@pytest.mark.parametrize("ruta", RUTAS)
def test_axe_sin_violaciones_serias(pagina, api, datos, ruta, tema, paleta):
    p = pagina
    p.emulate_media(reduced_motion="reduce")  # sin animaciones a medias que falseen el contraste
    p.add_init_script(f"localStorage.setItem('gestor.tema','{tema}');localStorage.setItem('gestor.paleta','{paleta}');")
    _ir(p, ruta)
    assert p.locator("html").get_attribute("data-theme") == ("dark" if tema == "oscuro" else "light")
    assert _graves(_axe(p)) == []


def test_axe_con_la_hoja_y_la_confirmacion_abiertas(pagina, api, datos):
    p = pagina
    p.emulate_media(reduced_motion="reduce")
    _ir(p, "/movimientos")
    p.get_by_role("button", name="Agregar movimiento").click()
    expect(p.get_by_role("dialog", name="Agregar movimiento")).to_be_visible()
    assert _graves(_axe(p)) == []
    p.keyboard.press("Escape")
    expect(p.get_by_role("dialog", name="Agregar movimiento")).to_be_hidden()
    p.get_by_role("button", name="Anular «COMPRA CAFE CENTRAL»").click()
    expect(p.get_by_role("dialog", name="Anular movimiento")).to_be_visible()
    assert _graves(_axe(p)) == []


@pytest.mark.parametrize("ruta", RUTAS)
def test_sin_violaciones_de_csp_ni_errores_de_consola(pagina, api, datos, ruta):
    p = pagina
    _ir(p, ruta)
    # tema y paleta: cambian atributos y clases sin estilos en línea
    p.evaluate("localStorage.setItem('gestor.tema','oscuro')")
    p.reload()
    expect(p.get_by_role("heading", level=1)).to_be_visible()
    p.wait_for_timeout(500)
    assert p.vigilante.csp == []
    assert p.vigilante.problemas == []
    p.vigilante.verificar()


@pytest.mark.parametrize("ruta", RUTAS)
def test_a_360_px_sin_desplazamiento_horizontal(pagina, api, datos, ruta):
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    _ir(p, ruta)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (ruta, p.evaluate(
        "[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1)"
        ".slice(0, 5).map(e => e.tagName + '.' + e.className)"))
    # nada del contenido queda tapado por el dock inferior al llegar al final
    p.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    p.wait_for_timeout(200)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.parametrize("ruta", RUTAS)
def test_teclado_recorre_todo_con_foco_visible_y_nombres(pagina, api, datos, ruta):
    p = pagina
    _ir(p, ruta)
    esperados = p.evaluate("""() => {
        const visible = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
            return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && !e.closest('[inert], dialog:not([open])'); };
        const sel = 'a[href], button, input, select, textarea, summary, [tabindex]';
        // en un grupo de radios solo hay una parada de Tab: el marcado o, si ninguno, el primero
        const parada = (e) => { if (e.type !== 'radio' || !e.name) return true;
            const g = [...document.querySelectorAll('input[type=radio]')].filter((x) => x.name === e.name && x.form === e.form);
            return (g.find((x) => x.checked) ?? g[0]) === e; };
        const lista = [...document.querySelectorAll(sel)].filter((e) => !e.disabled && e.tabIndex >= 0 && visible(e) && parada(e));
        lista.forEach((e, i) => e.setAttribute('data-tab-esperado', String(i)));
        return lista.length; }""")
    assert esperados > 3
    vistos: set[str] = set()
    problemas: list[str] = []
    p.keyboard.press("Tab")
    primero = p.evaluate("document.activeElement.textContent")
    assert "Saltar al contenido" in primero  # el primer foco es el enlace de salto
    for _ in range(esperados * 3):
        info = p.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return null;
            const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
            const nombre = e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].textContent)
                || e.getAttribute('aria-labelledby') || e.textContent || e.getAttribute('title') || e.value || '';
            const sombra = s.boxShadow && s.boxShadow !== 'none';
            const contorno = s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0;
            return { marca: e.getAttribute('data-tab-esperado'), etiqueta: e.tagName + (e.id ? '#' + e.id : ''),
                     nombre: nombre.trim(), indicador: Boolean(sombra || contorno),
                     enPantalla: r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth }; }""")
        if info is None:
            break
        if info["marca"] is not None:
            vistos.add(info["marca"])
        if not info["nombre"]:
            problemas.append(f"sin nombre accesible: {info['etiqueta']}")
        if not info["indicador"]:
            problemas.append(f"sin indicador de foco: {info['etiqueta']}")
        if not info["enPantalla"]:
            problemas.append(f"foco fuera de pantalla: {info['etiqueta']}")
        p.keyboard.press("Tab")
    assert problemas == []
    faltan = p.evaluate("""() => [...document.querySelectorAll('[data-tab-esperado]')].map(e => [e.getAttribute('data-tab-esperado'),
        e.tagName + (e.id ? '#' + e.id : '') + ' ' + (e.getAttribute('aria-label') || e.textContent || e.type).slice(0, 30)])""")
    assert len(vistos) == esperados, (f"alcanzó {len(vistos)} de {esperados}", [f for f in faltan if f[0] not in vistos])


def test_teclado_hoja_atrapa_el_foco_y_devuelve_el_foco(pagina, api, datos):
    p = pagina
    _ir(p, "/movimientos")
    abrir = p.get_by_role("button", name="Agregar movimiento")
    abrir.focus()
    p.keyboard.press("Enter")
    d = p.get_by_role("dialog", name="Agregar movimiento")
    expect(d).to_be_visible()
    dentro = []
    for _ in range(25):  # el foco nunca sale de la hoja
        p.keyboard.press("Tab")
        dentro.append(p.evaluate("(document.activeElement.closest('dialog[open]') ? 'si ' : 'NO ') + document.activeElement.tagName"))
    # al salir por el último control el foco pasa al navegador (BODY), nunca a la página de fondo
    assert all(x.startswith("si") or x == "NO BODY" for x in dentro), dentro
    p.keyboard.press("Escape")
    expect(d).to_be_hidden()
    expect(abrir).to_be_focused()


def test_teclado_filtro_de_tipo_se_mueve_con_flechas(pagina, api, datos):
    p = pagina
    _ir(p, "/movimientos")
    p.get_by_role("radio", name="Todos").focus()
    p.keyboard.press("ArrowRight")
    expect(p.get_by_role("radio", name="Gastos")).to_be_checked()
    expect(p.get_by_role("radio", name="Gastos")).to_be_focused()
