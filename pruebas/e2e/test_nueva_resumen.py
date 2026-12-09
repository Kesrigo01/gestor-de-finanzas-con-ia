"""Resumen, cuentas, categorías y presupuestos de la interfaz React bajo /nueva (pasos 10a y 10b).

Datos sembrados por la API; cada cifra visible se compara con la cadena que devuelve el servidor,
formateada aquí de forma independiente. El `Vigilante` falla ante errores de consola, de red o de CSP.
Para probar un compilado en otra carpeta: `GESTOR_INTERFAZ_DIST=/ruta/dist`.
"""

import json
import os
import re
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from pruebas.e2e.ayudas import manual, sembrar_cuenta_y_perfil  # noqa: F401  (misma convención de datos)
from pruebas.e2e.conftest import Vigilante

NB = " "
MES = "2026-03"
URL = ""


@pytest.fixture(autouse=True)
def _compilado_propio(monkeypatch):
    """Permite probar un compilado en otra carpeta sin tocar `interfaz/dist` (compartido)."""
    carpeta = os.environ.get("GESTOR_INTERFAZ_DIST")
    if carpeta:
        from app.web import rutas

        monkeypatch.setattr(rutas, "DIST", Path(carpeta))


# ---- formato independiente (misma regla que la interfaz: sin decimales si son «.00») ----------

def cop(valor: str) -> str:
    neg = valor.startswith("-")
    entero, _, fraccion = valor.lstrip("-").partition(".")
    if set(fraccion) <= {"0"}:
        fraccion = ""
    cuerpo = f"{int(entero):,}".replace(",", ".") + (f",{fraccion}" if fraccion else "")
    return f"{'-' if neg and Decimal(valor) != 0 else ''}${NB}{cuerpo}"


def pct(valor: str, decimales: int = 1) -> str:
    return f"{Decimal(valor):.{decimales}f}".replace(".", ",") + f"{NB}%"


# ---- datos sintéticos ------------------------------------------------------------------------

def _cats(api) -> dict:
    return {c["nombre"]: c for c in api.get("/categorias", params={"limite": 200}).json()["items"]}


def _tx(api, cuenta, fecha, importe, tipo, descripcion, categoria=None):
    r = api.post("/transacciones", json={"cuenta_id": cuenta["id"], "fecha": fecha, "importe": importe,
                                          "tipo": tipo, "descripcion": descripcion, "categoria_id": categoria})
    assert r.status_code == 201, r.text


@pytest.fixture
def datos(api):
    """Febrero y marzo de 2026: ingresos, gastos con centavos, sin categoría y un reembolso neto."""
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    cats = _cats(api)
    ali, tra, rop = (cats[n]["id"] for n in ("Alimentación", "Transporte", "Ropa"))
    _tx(api, cuenta, "2026-02-01", "2000000.00", "ingreso", "Nómina febrero")
    _tx(api, cuenta, "2026-02-10", "-50000.00", "gasto", "Mercado febrero", ali)
    _tx(api, cuenta, "2026-03-01", "3000000.00", "ingreso", "Nómina marzo")
    _tx(api, cuenta, "2026-03-02", "-45000.00", "gasto", "Mercado", ali)
    _tx(api, cuenta, "2026-03-03", "-8500.50", "gasto", "Panadería", ali)
    _tx(api, cuenta, "2026-03-04", "-20000.00", "gasto", "Bus", tra)
    _tx(api, cuenta, "2026-03-05", "-2000.00", "gasto", "Sin categoría")
    _tx(api, cuenta, "2026-03-09", "30.00", "gasto", "Devolución camiseta", rop)  # reembolso neto
    assert api.put(f"/presupuestos/{ali}/{MES}", json={"importe": "10000.00"}).status_code == 200  # se supera
    assert api.put(f"/presupuestos/{tra}/{MES}", json={"importe": "100000.00"}).status_code == 200
    assert api.put(f"/presupuestos/{cats['Entretenimiento']['id']}/{MES}", json={"importe": "0.00"}).status_code == 200  # sin tope
    return {"cuenta": cuenta, "cats": cats}


def _dash(api, mes=MES):
    return api.get("/dashboard", params={"mes": mes}).json()


def _abrir(p, ruta="", mes=MES):
    q = f"?mes={mes}" if mes else ""
    p.goto(f"{p.base}{URL}{ruta}{q}")
    p.wait_for_selector("h1")


def _kpi(p, titulo):
    return p.locator("article", has=p.locator("h2", has_text=re.compile(rf"^{titulo}"))).first


def _valor(kpi):
    return kpi.locator("p").first.locator('span[aria-hidden="true"]')


# ================================================================== 10a · resumen =================

def test_cifras_exactas_frente_al_servidor_y_al_acabar_la_animacion(compilado, pagina, api, datos):
    d = _dash(api)
    _abrir(pagina)
    p = pagina
    for titulo, clave in (("Ingreso", "ingreso"), ("Gasto neto", "gasto"), ("Balance", "balance")):
        expect(_valor(_kpi(p, titulo))).to_have_text(cop(d[clave]))
    c = d["clasificacion"]
    expect(_valor(_kpi(p, "Por clasificar"))).to_have_text(f"{c['pendientes']} pendiente" + ("" if c["pendientes"] == 1 else "s"))
    # comparación con febrero (con base positiva y con diferencias): texto del servidor, sin signos inventados
    cmp = d["comparacion"]
    assert cmp["anterior_tiene_datos"] and cmp["mes_anterior"] == "2026-02"
    dif = cmp["ingreso"]["diferencia"]
    expect(_kpi(p, "Ingreso")).to_contain_text(f"{cop(dif)} más que en febrero de 2026")
    expect(_kpi(p, "Ingreso")).to_contain_text(pct(cmp["ingreso"]["porcentaje"]))
    # gasto: neutro y con palabras («menos que»), sin color de bueno o malo
    assert Decimal(cmp["gasto"]["diferencia"]) > 0
    expect(_kpi(p, "Gasto neto")).to_contain_text("más que en febrero de 2026")
    assert _kpi(p, "Gasto neto").locator(".cb-delta.is-neutral").count() == 1
    # el estado vigente anuncia el mes
    expect(p.get_by_role("status").filter(has_text="Mostrando marzo de 2026.")).to_have_count(1)


def test_medidor_presupuesto_usado_con_la_formula_del_servidor(compilado, pagina, api, datos):
    t = _dash(api)["presupuesto_total"]
    assert t is not None and t["excedido"] is False
    _abrir(pagina)
    p = pagina
    expect(p.get_by_role("img", name=f"Presupuesto usado: {pct(t['porcentaje_usado'])}")).to_be_visible()
    expect(p.get_by_text(f"Quedan {cop(t['restante'])}")).to_be_visible()
    expect(p.get_by_text(f"Gastado {cop(t['gastado'])} de {cop(t['presupuesto'])}.", exact=False)).to_be_visible()
    expect(p.get_by_text(f"Incluye: {', '.join(t['categorias'])}.")).to_be_visible()
    assert "Entretenimiento" not in t["categorias"]  # presupuesto 0 = sin tope, fuera del medidor


def test_barras_de_evolucion_botones_exactos_teclado_y_tabla(compilado, pagina, api, datos):
    ev = api.get("/graficos/evolucion", params={"desde": "2025-04", "hasta": MES}).json()
    _abrir(pagina)
    p = pagina
    grupo = p.get_by_role("group", name=re.compile("Evolución mensual"))
    botones = grupo.get_by_role("button")
    expect(botones).to_have_count(12)
    ultimo = ev["meses"][-1]
    assert ultimo["mes"] == MES
    esperado = (f"marzo de 2026: gasto {cop(ultimo['gasto'])}, ingreso {cop(ultimo['ingreso'])}, "
                f"balance {cop(ultimo['balance'])}")
    expect(botones.nth(11)).to_have_attribute("aria-label", esperado)
    expect(botones.nth(0)).to_have_attribute("aria-label", re.compile(r"sin datos$"))
    botones.nth(11).focus()
    p.keyboard.press("ArrowLeft")
    expect(botones.nth(10)).to_be_focused()
    expect(botones.nth(10)).to_have_attribute("aria-pressed", "true")
    p.keyboard.press("Home")
    expect(botones.nth(0)).to_be_focused()
    p.keyboard.press("End")
    p.keyboard.press("Enter")
    expect(botones.nth(11)).to_have_attribute("aria-pressed", "true")
    # lectura del mes activo: una franja propia que no flota sobre las barras
    lectura = p.locator(".cb-tip").first
    expect(lectura).to_contain_text("marzo de 2026")
    # promedio con la cifra del servidor
    expect(p.get_by_text(f"promedio {cop(ev['promedios']['gasto'])}")).to_be_visible()
    # la serie Balance diverge desde cero
    p.get_by_role("group", name="Serie del gráfico").get_by_text("Balance").click()
    expect(p.get_by_role("radio", name="Balance")).to_be_checked()
    p.get_by_text("Ver como tabla").first.click()
    expect(p.get_by_role("table", name="Gasto, ingreso y balance por mes")).to_contain_text(cop(ultimo["gasto"]))


def test_la_lectura_del_mes_no_tapa_barras_ni_la_etiqueta_del_promedio(compilado, pagina, api, datos):
    _abrir(pagina)
    p = pagina
    expect(p.get_by_role("group", name=re.compile("Evolución mensual")).get_by_role("button")).to_have_count(12)
    # medir solo cuando la maqueta deja de moverse (datos cargados y animaciones terminadas)
    p.wait_for_function(
        """() => new Promise(ok => {
            const foto = () => JSON.stringify([...document.querySelectorAll('.cb-tip, [role=group] button')]
                .map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }));
            const a = foto();
            setTimeout(() => ok(a === foto() && document.getAnimations().every(x => x.playState !== 'running')), 150);
        })"""
    )
    lectura = p.locator(".cb-tip").first.bounding_box()
    etiqueta = p.get_by_text(re.compile(r"^\s*promedio ")).first.bounding_box()
    grupo = p.get_by_role("group", name=re.compile("Evolución mensual")).bounding_box()
    assert lectura and etiqueta and grupo
    # la franja termina antes de la etiqueta del promedio y antes de la zona de barras
    assert lectura["y"] + lectura["height"] <= etiqueta["y"] + 0.5
    assert lectura["y"] + lectura["height"] <= grupo["y"] + 0.5
    for i in range(12):
        b = p.get_by_role("group", name=re.compile("Evolución mensual")).get_by_role("button").nth(i).bounding_box()
        assert b and (lectura["y"] + lectura["height"] <= b["y"] + 0.5)


def test_calendario_dona_y_reparto_cuadran_con_el_total_del_servidor(compilado, pagina, api, datos):
    d = _dash(api)
    partes = d["distribucion"]["partes"]
    negativas = [c for c in d["categorias"] if Decimal(c["gasto"]) < 0]
    assert d["distribucion"]["excluidas"] == len(negativas) == 1
    # partes positivas - reembolsos netos = gasto neto del servidor (suma independiente en Decimal)
    positivas = sum((Decimal(x["gasto"]) for x in partes), Decimal("0"))
    reembolsos = sum((-Decimal(c["gasto"]) for c in negativas), Decimal("0"))
    assert positivas - reembolsos == Decimal(d["gasto"])
    assert sum((Decimal(x["participacion"]) for x in partes), Decimal("0")) == Decimal("100.0")
    _abrir(pagina)
    p = pagina
    for x in partes:
        expect(p.get_by_role("button", name=f"{x['nombre']}: {cop(x['gasto'])} ({pct(x['participacion'])})")).to_be_visible()
    # el reembolso se explica con su nombre e importe, sin sumar en el navegador
    expect(p.get_by_text("1 categoría con reembolso neto queda fuera del reparto.", exact=False)).to_be_visible()
    expect(p.get_by_text("ya las descuenta", exact=False)).to_be_visible()
    expect(p.get_by_text(f"{negativas[0]['nombre']}: {cop(negativas[0]['gasto'])}")).to_be_visible()
    # calendario: una celda enfocable por día con el importe exacto; la del reembolso, sin color
    cal = p.get_by_role("table", name=re.compile("^Gasto por día"))
    expect(cal.get_by_role("button")).to_have_count(31)
    dia = cal.get_by_role("button", name=re.compile(r"^lunes 2 mar 2026: "))
    expect(dia).to_have_attribute("aria-label", f"lunes 2 mar 2026: ${NB}45.000,00, 1 movimiento")
    expect(cal.get_by_role("button", name=re.compile(r"lunes 9 mar 2026: .*reembolso neto"))).to_have_count(1)
    dia.focus()
    p.keyboard.press("ArrowRight")
    expect(cal.get_by_role("button", name=re.compile(r"^martes 3 mar 2026"))).to_be_focused()
    expect(p.get_by_text(re.compile(r"^martes 3 mar 2026: "))).to_be_visible()


def test_presupuesto_por_categoria_tabla_de_categorias_y_huecos(compilado, pagina, api, datos):
    d = _dash(api)
    _abrir(pagina)
    p = pagina
    lineas = {x["nombre"]: x for x in d["presupuestos"]}
    ali = lineas["Alimentación"]
    assert ali["excedido"] is True and lineas["Entretenimiento"]["porcentaje_usado"] is None
    bloque = p.get_by_role("region", name="Presupuesto por categoría")
    barra = bloque.get_by_role("progressbar", name="Uso del presupuesto de Alimentación")
    texto = f"{cop(ali['gastado'])} de {cop(ali['presupuesto'])} · {pct(ali['porcentaje_usado'])}"
    expect(barra).to_have_attribute("aria-valuetext", f"{texto}, superado")
    expect(bloque.get_by_text("Superado").first).to_be_visible()
    expect(bloque.get_by_text(f"{cop(lineas['Entretenimiento']['gastado'])} de {cop('0.00')} · sin tope")).to_be_visible()
    assert bloque.get_by_role("progressbar", name="Uso del presupuesto de Entretenimiento").count() == 0  # sin barra si no hay tope
    # tabla de categorías: gasto, anterior, diferencia y porcentaje; «Sin categoría» incluida
    tabla = p.get_by_role("table", name="Gasto por categoría").first
    for c in d["categorias"]:
        fila = tabla.get_by_role("row").filter(has=p.get_by_role("rowheader", name=c["nombre"], exact=True))
        expect(fila).to_contain_text(cop(c["gasto"]))
        expect(fila).to_contain_text(cop(c["anterior"]))
    expect(tabla).to_contain_text("Sin categoría")
    # real frente a previsto: sin previsión guardada; la del mes siguiente (abril, ya pasado) no se generó
    expect(p.get_by_role("region", name="Real frente a previsto").get_by_text("Aún no disponible").first).to_be_visible()
    expect(p.get_by_role("region", name="Gasto previsto del próximo mes")
           .get_by_text("No se generó una previsión para este mes.")).to_be_visible()
    rvp = p.get_by_role("table", name="Gasto real; previsto aún no disponible")
    expect(rvp).to_contain_text(cop(d["gasto"]))


def test_mes_en_la_url_atras_adelante_y_anuncio(compilado, pagina, api, datos):
    p = pagina
    _abrir(p)
    p.get_by_role("button", name=re.compile("Mes anterior")).click()
    expect(p).to_have_url(re.compile(r"\?mes=2026-02$"))
    expect(p.get_by_role("heading", level=2, name="febrero de 2026")).to_be_visible()
    expect(p.get_by_role("status").filter(has_text="Mostrando febrero de 2026.")).to_have_count(1)
    d = _dash(api, "2026-02")
    expect(_valor(_kpi(p, "Ingreso"))).to_have_text(cop(d["ingreso"]))
    p.go_back()
    expect(p).to_have_url(re.compile(r"\?mes=2026-03$"))
    expect(p.get_by_role("heading", level=2, name="marzo de 2026")).to_be_visible()
    p.go_forward()
    expect(p.get_by_role("heading", level=2, name="febrero de 2026")).to_be_visible()
    p.get_by_role("button", name=re.compile("Mes siguiente")).click()
    expect(p.get_by_role("heading", level=2, name="marzo de 2026")).to_be_visible()
    # recarga directa de una ruta con mes (con las peticiones anteriores ya terminadas)
    expect(_valor(_kpi(p, "Ingreso"))).to_have_text(cop(_dash(api)["ingreso"]))
    p.wait_for_load_state("networkidle")
    p.reload()
    expect(_valor(_kpi(p, "Ingreso"))).to_have_text(cop(_dash(api)["ingreso"]))


def test_mes_invalido_se_valida_sin_llamar_a_la_api(compilado, pagina, api, datos):
    p = pagina
    meses: list[str] = []
    p.on("request", lambda r: meses.append(parse_qs(urlsplit(r.url).query).get("mes", [""])[0])
         if urlsplit(r.url).path == "/api/v1/dashboard" else None)
    _abrir(p, mes="9999-12")  # fuera de rango: vuelve al mes en curso, sin 422
    expect(p.get_by_text("no es válido; se muestra el mes en curso")).to_be_visible()
    expect(p.get_by_role("status").filter(has_text="Mostrando")).to_have_count(1)
    assert "9999-12" not in meses and all(re.fullmatch(r"\d{4}-\d{2}", m) for m in meses)
    assert "mes=9999-12" not in p.url
    # un valor no válido tecleado en el campo muestra el aviso y no navega
    entrada = p.get_by_label("Mes (AAAA-MM)")
    url_antes = p.url
    p.evaluate("""() => { const i = document.querySelector('input[type=month]'); i.type = 'text';
                 const s = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
                 s.call(i, '2026-13'); i.dispatchEvent(new Event('input', { bubbles: true })); }""")
    alerta = p.get_by_role("alert").filter(has_text="formato AAAA-MM")
    expect(alerta).to_be_visible()
    expect(p.get_by_text("Formato AAAA-MM, por ejemplo 2026-03.")).to_be_visible()
    assert p.url == url_antes
    assert entrada.count() == 1


def test_mes_sin_datos_estado_vacio_con_acciones_y_mes_parcial(compilado, pagina, api, datos):
    p = pagina
    _abrir(p, mes="2026-04")
    expect(p.get_by_role("heading", name="Sin movimientos en abril de 2026")).to_be_visible()
    expect(p.get_by_role("link", name="Importar movimientos").first).to_have_attribute("href", f"{URL}/importar")
    expect(p.get_by_role("link", name="Agregar movimiento")).to_be_visible()
    # sin datos no hay tarjetas de cifras ni «cero» inventado
    assert p.locator("article").count() == 0
    # mes en curso: nota de mes parcial con el mes anterior completo
    hoy = api.get("/dashboard").json()
    _abrir(p, mes=hoy["mes"])
    if hoy["parcial"]:
        expect(p.get_by_text("las cifras son parciales", exact=False)).to_be_visible()


def test_comparacion_sin_base_positiva_y_sin_mes_anterior(compilado, pagina, api, datos):
    """Textos de la interfaz actual: sin mes anterior y «porcentaje no calculable»."""
    p = pagina
    _abrir(p, mes="2026-02")  # enero de 2026 no tiene movimientos
    expect(_kpi(p, "Ingreso")).to_contain_text("Sin movimientos en enero de 2026: no hay con qué comparar.")
    # marzo frente a febrero con balance: base de febrero positiva
    cuenta = datos["cuenta"]
    _tx(api, cuenta, "2026-05-01", "-1000.00", "gasto", "Gasto de mayo")  # abril sin datos, mayo con gasto
    _tx(api, cuenta, "2026-04-01", "-10.00", "gasto", "Gasto de abril")  # balance de abril negativo
    _tx(api, cuenta, "2026-06-01", "5000.00", "ingreso", "Ingreso de junio")
    d = _dash(api, "2026-05")
    assert d["comparacion"]["balance"]["porcentaje"] is None  # base (abril) no positiva
    _abrir(p, mes="2026-05")
    expect(_kpi(p, "Balance")).to_contain_text("porcentaje no calculable porque la base no es positiva.")


def test_error_de_un_bloque_se_reintenta_sin_perder_el_resto(compilado, pagina, api, datos):
    p = pagina
    p.route("**/api/v1/graficos/calendario**", lambda r: r.fulfill(
        status=500, content_type="application/problem+json",
        body=json.dumps({"codigo": "error_interno", "title": "Error interno"})))
    p.esperar(500, "GET", "/api/v1/graficos/calendario", 1)
    _abrir(p)
    expect(p.get_by_role("alert").filter(has_text="Ocurrió un error interno")).to_be_visible()
    expect(_valor(_kpi(p, "Ingreso"))).to_have_text(cop(_dash(api)["ingreso"]))  # el resto sigue vivo
    p.unroute("**/api/v1/graficos/calendario**")
    p.get_by_role("button", name="Reintentar").click()
    expect(p.get_by_role("table", name=re.compile("^Gasto por día"))).to_be_visible()


def test_error_del_dashboard_reintento_y_respuesta_antigua_descartada(compilado, pagina, api, datos):
    p = pagina
    p.route("**/api/v1/dashboard**", lambda r: r.fulfill(
        status=500, content_type="application/problem+json",
        body=json.dumps({"codigo": "error_interno", "title": "Error interno"})))
    p.esperar(500, "GET", "/api/v1/dashboard", 1)
    _abrir(p)
    expect(p.get_by_role("heading", name="No se pudo cargar").first).to_be_visible()
    p.unroute("**/api/v1/dashboard**")
    p.get_by_role("button", name="Reintentar").first.click()
    expect(_valor(_kpi(p, "Ingreso"))).to_have_text(cop(_dash(api)["ingreso"]))

    # cambio de mes rápido: la respuesta lenta de marzo no pisa a abril
    def lento(ruta):
        if "mes=2026-03" in ruta.request.url:
            r = ruta.fetch()
            p.wait_for_timeout(1200)
            ruta.fulfill(response=r)
        else:
            ruta.continue_()

    p.route("**/api/v1/dashboard**", lento)
    _abrir(p, mes="2026-03")
    p.get_by_role("button", name=re.compile("Mes siguiente")).click()
    expect(p.get_by_role("heading", name="Sin movimientos en abril de 2026")).to_be_visible()
    p.wait_for_timeout(1800)
    expect(p.get_by_role("heading", name="Sin movimientos en abril de 2026")).to_be_visible()
    assert p.locator("article").count() == 0
    p.unroute("**/api/v1/dashboard**")


def test_movimiento_reducido_cifras_directas_y_sin_nada_fuera_del_origen(compilado, navegador, servidor_web, api, datos):
    ctx = navegador.new_context(locale="es-CO", timezone_id="America/Bogota", reduced_motion="reduce",
                                viewport={"width": 1280, "height": 900})
    p = ctx.new_page()
    p.vigilante = Vigilante(p)
    origen = urlsplit(servidor_web).netloc
    ajenas: list[str] = []
    p.on("request", lambda r: ajenas.append(r.url) if urlsplit(r.url).netloc != origen else None)
    try:
        p.goto(f"{servidor_web}{URL}?mes={MES}")
        kpi = _kpi(p, "Ingreso")
        kpi.wait_for()
        # directo: ni un solo cuadro intermedio
        assert _valor(kpi).inner_text() == cop(_dash(api)["ingreso"])
        assert ajenas == []
    finally:
        try:
            p.vigilante.verificar()
        finally:
            ctx.close()


def test_resumen_a_360_px_sin_desborde_y_con_foco_visible(compilado, pagina, api, datos):
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    _abrir(p)
    expect(_valor(_kpi(p, "Ingreso"))).to_have_text(cop(_dash(api)["ingreso"]))
    p.wait_for_timeout(800)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    # la lectura del mes (no flotante) cabe en el ancho
    caja = p.locator(".cb-tip").first.bounding_box()
    assert caja and caja["x"] >= 0 and caja["x"] + caja["width"] <= 360
    # teclado: el primer foco es «Saltar al contenido» y el foco tiene contorno
    p.keyboard.press("Tab")
    expect(p.get_by_text("Saltar al contenido")).to_be_focused()
    p.keyboard.press("Tab")
    assert p.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none"


def test_dock_movil_opaco_en_oscuro_sobre_tarjetas(compilado, navegador, servidor_web, datos):
    ctx = navegador.new_context(locale="es-CO", timezone_id="America/Bogota", viewport={"width": 360, "height": 740})
    ctx.add_init_script("localStorage.setItem('gestor.tema', 'oscuro')")
    p = ctx.new_page()
    p.vigilante = Vigilante(p)
    try:
        p.goto(f"{servidor_web}{URL}?mes={MES}")
        p.wait_for_selector("nav[aria-label='Herramientas']")
        fondo = p.evaluate("getComputedStyle(document.querySelector(\"nav[aria-label='Herramientas']\")).backgroundColor")
        m = re.fullmatch(r"rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)", fondo)
        assert m, fondo
        assert float(m.group(4) or 1) == 1.0, f"el dock debe ser opaco, fue {fondo}"
        blur = p.evaluate("getComputedStyle(document.querySelector(\"nav[aria-label='Herramientas']\")).backdropFilter")
        assert blur in ("none", "")
    finally:
        try:
            p.vigilante.verificar()
        finally:
            ctx.close()


# ================================================================== 10b · cuentas ===================

def _pedidos_de_escritura(p) -> list:
    registro: list = []
    p.on("request", lambda r: registro.append((r.method, urlsplit(r.url).path, r.headers.get("x-app-request")))
         if r.method != "GET" and urlsplit(r.url).path.startswith("/api/") else None)
    return registro


def test_cuentas_vacio_alta_validacion_duplicado_y_x_app_request(compilado, pagina, api):
    p = pagina
    escrituras = _pedidos_de_escritura(p)
    p.esperar(409, "POST", "/api/v1/cuentas", 1)
    p.goto(f"{p.base}{URL}/cuentas")
    expect(p.get_by_role("heading", name="Todavía no hay cuentas")).to_be_visible()
    p.get_by_role("button", name="Crear cuenta").click()
    expect(p.get_by_text("Escriba un nombre.")).to_be_visible()
    expect(p.get_by_label("Nombre de la cuenta")).to_be_focused()
    assert p.get_by_label("Nombre de la cuenta").get_attribute("aria-invalid") == "true"
    p.get_by_label("Nombre de la cuenta").fill("  Cuenta Prueba  ")
    p.get_by_label("Tipo", exact=True).select_option(label="Tarjeta")
    p.get_by_role("button", name="Crear cuenta").click()
    expect(p.get_by_text("Se creó la cuenta «Cuenta Prueba».")).to_be_visible()
    expect(p.get_by_role("cell", name="Tarjeta")).to_be_visible()
    expect(p.get_by_role("rowheader", name="Cuenta Prueba")).to_be_visible()
    expect(p.get_by_label("Nombre de la cuenta")).to_have_value("")
    expect(p.get_by_label("Nombre de la cuenta")).to_be_focused()
    assert api.get("/cuentas").json()["items"][0]["tipo"] == "tarjeta"
    p.get_by_label("Nombre de la cuenta").fill("Cuenta Prueba")
    p.get_by_role("button", name="Crear cuenta").click()
    expect(p.get_by_text("Ya existe una con ese nombre.")).to_be_visible()
    assert escrituras and all(h == "1" for _, _, h in escrituras), escrituras


def test_cuentas_activar_y_renombrar_devuelven_el_foco(compilado, pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    p.goto(f"{p.base}{URL}/cuentas")
    p.get_by_role("button", name="Desactivar la cuenta «Cuenta Prueba»").click()
    expect(p.get_by_role("button", name="Activar la cuenta «Cuenta Prueba»")).to_be_focused()
    expect(p.get_by_role("cell", name="Inactiva")).to_be_visible()
    p.get_by_role("button", name="Renombrar la cuenta «Cuenta Prueba»").click()
    expect(p.get_by_role("dialog", name="Renombrar cuenta")).to_be_visible()
    expect(p.get_by_label("Nombre", exact=True)).to_be_focused()
    p.get_by_label("Nombre", exact=True).fill("")
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Escriba un nombre.")).to_be_visible()
    p.get_by_label("Nombre", exact=True).fill("Cuenta Nueva")
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Nombre actualizado.")).to_be_visible()
    expect(p.get_by_role("button", name="Renombrar la cuenta «Cuenta Nueva»")).to_be_focused()
    # Escape cierra y devuelve el foco al botón que lo abrió
    p.get_by_role("button", name="Renombrar la cuenta «Cuenta Nueva»").click()
    p.keyboard.press("Escape")
    expect(p.get_by_role("dialog")).to_have_count(0)
    expect(p.get_by_role("button", name="Renombrar la cuenta «Cuenta Nueva»")).to_be_focused()


def test_cuentas_error_de_aviso_persistente_y_error_de_carga_con_reintento(compilado, pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    cuenta_id = api.get("/cuentas").json()["items"][0]["id"]
    p.route("**/api/v1/cuentas/*", lambda r: r.fulfill(
        status=500, content_type="application/problem+json",
        body=json.dumps({"codigo": "error_interno", "title": "Error interno"})) if r.request.method == "PATCH" else r.continue_())
    p.esperar(500, "PATCH", f"/api/v1/cuentas/{cuenta_id}", 1)
    p.goto(f"{p.base}{URL}/cuentas")
    p.get_by_role("button", name="Desactivar la cuenta «Cuenta Prueba»").click()
    alerta = p.get_by_role("region", name="Avisos").get_by_role("alert")
    expect(alerta).to_contain_text("Ocurrió un error interno")
    p.wait_for_timeout(7000)  # no desaparece solo
    expect(alerta).to_be_visible()
    alerta.get_by_role("button", name="Cerrar aviso").click()
    expect(alerta).to_have_count(0)
    # error de carga de la lista y Reintentar
    p.route("**/api/v1/cuentas?**", lambda r: r.fulfill(
        status=500, content_type="application/problem+json",
        body=json.dumps({"codigo": "error_interno", "title": "Error interno"})))
    p.esperar(500, "GET", "/api/v1/cuentas", 1)
    p.reload()
    expect(p.get_by_role("heading", name="No se pudo cargar")).to_be_visible()
    p.unroute("**/api/v1/cuentas?**")
    p.get_by_role("button", name="Reintentar").click()
    expect(p.get_by_role("rowheader", name="Cuenta Prueba")).to_be_visible()


def test_cuentas_texto_hostil_se_muestra_como_texto_y_360_px(compilado, pagina, api):
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    hostil = '<img src=x onerror="window.__xss_hit(1)">'
    api.post("/cuentas", json={"nombre": hostil, "tipo": "otra"})
    p.goto(f"{p.base}{URL}/cuentas")
    expect(p.get_by_role("rowheader", name=hostil)).to_be_visible()
    p.wait_for_timeout(500)
    assert p.vigilante.xss == []
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    # tabla apilada: conserva roles de tabla
    assert p.get_by_role("table").first.get_attribute("role") == "table"
    assert p.get_by_role("row").nth(1).is_visible()
    for boton in p.get_by_role("button", name=re.compile("Renombrar|Desactivar")).all():
        caja = boton.bounding_box()
        assert caja and caja["height"] >= 43 and caja["x"] >= 0 and caja["x"] + caja["width"] <= 360, caja


# ================================================================== 10b · categorías ================

def test_categorias_alta_naturaleza_renombrar_y_estado(compilado, pagina, api):
    p = pagina
    p.esperar(409, "POST", "/api/v1/categorias", 1)
    p.goto(f"{p.base}{URL}/categorias")
    expect(p.get_by_role("rowheader", name="Alimentación")).to_be_visible()
    expect(p.get_by_role("cell", name="Gasto").first).to_be_visible()
    p.get_by_role("button", name="Crear categoría").click()
    expect(p.get_by_text("Escriba un nombre.")).to_be_visible()
    p.get_by_label("Nombre de la categoría").fill("Mascotas")
    p.get_by_label("Naturaleza").select_option(label="Ingreso")
    p.get_by_role("button", name="Crear categoría").click()
    expect(p.get_by_text("Se creó la categoría «Mascotas».")).to_be_visible()
    fila = p.get_by_role("row").filter(has=p.get_by_role("rowheader", name="Mascotas", exact=True))
    expect(fila.get_by_role("cell", name="Ingreso")).to_be_visible()
    assert _cats(api)["Mascotas"]["naturaleza"] == "ingreso"
    p.get_by_label("Nombre de la categoría").fill("Mascotas")
    p.get_by_role("button", name="Crear categoría").click()
    expect(p.get_by_text("Ya existe una con ese nombre.")).to_be_visible()
    p.get_by_role("button", name="Desactivar la categoría «Mascotas»").click()
    expect(p.get_by_role("button", name="Activar la categoría «Mascotas»")).to_be_focused()
    p.get_by_role("button", name="Renombrar la categoría «Mascotas»").click()
    p.get_by_label("Nombre", exact=True).fill("Animales")
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_role("button", name="Renombrar la categoría «Animales»")).to_be_focused()
    assert "Animales" in _cats(api) and _cats(api)["Animales"]["activa"] is False


# ================================================================== 10b · presupuestos ==============

def test_presupuestos_paridad_desactivadas_validacion_y_foco(compilado, pagina, api):
    p = pagina
    cats = _cats(api)
    api.put(f"/presupuestos/{cats['Ropa']['id']}/2026-03", json={"importe": "55000.00"})
    api.patch(f"/categorias/{cats['Ropa']['id']}", json={"activa": False})
    api.patch(f"/categorias/{cats['Educación']['id']}", json={"activa": False})
    escrituras = _pedidos_de_escritura(p)
    p.goto(f"{p.base}{URL}/presupuestos?mes=2026-03")
    expect(p.get_by_role("rowheader", name="Ropa (desactivada)")).to_be_visible()
    expect(p.get_by_label("Presupuesto de Ropa para marzo de 2026")).to_have_value("55000.00")
    expect(p.get_by_role("rowheader", name="Educación")).to_have_count(0)  # inactiva y sin presupuesto
    expect(p.get_by_role("rowheader", name="Salario")).to_have_count(0)  # ingreso: no tiene presupuesto
    expect(p.get_by_role("status").filter(has_text="Presupuestos de marzo de 2026 cargados.")).to_have_count(1)
    campo = p.get_by_label("Presupuesto de Ropa para marzo de 2026")
    guardar = p.get_by_role("button", name="Guardar presupuesto de Ropa")
    campo.fill("60.000")
    guardar.click()
    error = p.get_by_text("Escriba un importe positivo con punto decimal (0 si no quiere tope).")
    expect(error).to_be_visible()
    expect(campo).to_be_focused()
    assert campo.get_attribute("aria-invalid") == "true"
    campo.fill("60000")
    guardar.click()
    expect(p.get_by_text("Presupuesto de Ropa guardado.")).to_be_visible()
    expect(campo).to_have_value("60000.00")
    expect(guardar).to_be_focused()
    expect(error).to_have_count(0)
    assert api.get("/presupuestos", params={"mes": "2026-03"}).json()["items"][0]["importe"] == "60000.00"
    campo.fill("70000")
    campo.press("Enter")  # el teclado guarda sin ratón
    expect(campo).to_have_value("70000.00")
    assert escrituras and all(h == "1" for _, _, h in escrituras)
    # mes siguiente: sin presupuesto para Ropa (la desactivada ya no aparece), con anuncio
    p.get_by_role("button", name=re.compile("Mes siguiente")).click()
    expect(p).to_have_url(re.compile(r"\?mes=2026-04$"))
    expect(p.get_by_role("rowheader", name="Ropa (desactivada)")).to_have_count(0)
    expect(p.get_by_role("status").filter(has_text="Presupuestos de abril de 2026 cargados.")).to_have_count(1)


def test_presupuestos_error_del_servidor_y_vacio_sin_categorias_de_gasto(compilado, pagina, api):
    p = pagina
    cats = _cats(api)
    g = next(c for c in cats.values() if c["naturaleza"] == "gasto")
    p.route(f"**/api/v1/presupuestos/{g['id']}/2026-03", lambda r: r.fulfill(
        status=422, content_type="application/problem+json",
        body=json.dumps({"codigo": "validacion", "title": "Validación", "errores": []})))
    p.esperar(422, "PUT", f"/api/v1/presupuestos/{g['id']}/2026-03", 1)
    p.goto(f"{p.base}{URL}/presupuestos?mes=2026-03")
    campo = p.get_by_label(f"Presupuesto de {g['nombre']} para marzo de 2026")
    campo.fill("1000")
    p.get_by_role("button", name=f"Guardar presupuesto de {g['nombre']}").click()
    expect(p.get_by_text("Hay datos que no son válidos. Revise el formulario.")).to_be_visible()
    p.unroute(f"**/api/v1/presupuestos/{g['id']}/2026-03")
    # desactivar toda categoría de gasto: estado vacío con enlace
    for c in cats.values():
        if c["naturaleza"] == "gasto":
            api.patch(f"/categorias/{c['id']}", json={"activa": False})
    p.reload()
    expect(p.get_by_role("heading", name="No hay categorías de gasto activas")).to_be_visible()
    expect(p.get_by_role("link", name="Ir a categorías")).to_have_attribute("href", f"{URL}/categorias")


def test_presupuestos_mes_invalido_y_360_px(compilado, pagina, api):
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    meses: list[str] = []
    p.on("request", lambda r: meses.append(parse_qs(urlsplit(r.url).query).get("mes", [""])[0])
         if urlsplit(r.url).path == "/api/v1/presupuestos" else None)
    p.goto(f"{p.base}{URL}/presupuestos?mes=abc")
    expect(p.get_by_role("rowheader", name="Alimentación")).to_be_visible()
    assert "abc" not in meses and meses and all(re.fullmatch(r"\d{4}-\d{2}", m) for m in meses)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    campo = p.get_by_label(re.compile(r"^Presupuesto de Alimentación para"))
    caja = campo.bounding_box()
    assert caja and caja["x"] >= 0 and caja["x"] + caja["width"] <= 360 and caja["height"] >= 43


# ================================================================== capturas reales =================

@pytest.mark.skipif(not os.environ.get("GESTOR_CAPTURAS"), reason="solo bajo demanda: GESTOR_CAPTURAS=/carpeta")
def test_capturas_reales(compilado, navegador, servidor_web, api, datos):
    """Capturas de pantallas reales (no la muestra) en escritorio y 360 px, claro y oscuro."""
    carpeta = Path(os.environ["GESTOR_CAPTURAS"])
    carpeta.mkdir(parents=True, exist_ok=True)
    cuenta = datos["cuenta"]
    ali = datos["cats"]["Alimentación"]["id"]
    for i, mes in enumerate(("2025-04", "2025-05", "2025-06", "2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12", "2026-01")):
        _tx(api, cuenta, f"{mes}-05", f"{2800000 + i * 90000}.00", "ingreso", f"Nómina {mes}")
        _tx(api, cuenta, f"{mes}-12", f"-{1200000 + (i % 4) * 310000}.00", "gasto", f"Gastos {mes}", ali)
    for dia in (3, 4, 7, 10, 11, 14, 18, 19, 20, 24, 26, 28, 30):
        _tx(api, cuenta, f"2026-03-{dia:02d}", f"-{15000 + dia * 4300}.50", "gasto", f"Compra {dia}", ali if dia % 2 else None)
    for tema in ("claro", "oscuro"):
        for nombre, (ancho, alto) in {"escritorio": (1440, 900), "movil": (360, 740)}.items():
            ctx = navegador.new_context(locale="es-CO", timezone_id="America/Bogota", viewport={"width": ancho, "height": alto})
            ctx.add_init_script(f"localStorage.setItem('gestor.tema', '{tema}')")
            p = ctx.new_page()
            p.vigilante = Vigilante(p)
            try:
                for pantalla, ruta in (("resumen", f"?mes={MES}"), ("cuentas", ""), ("categorias", ""), ("presupuestos", f"?mes={MES}")):
                    sub = "" if pantalla == "resumen" else f"/{pantalla}"
                    p.goto(f"{servidor_web}{URL}{sub}{ruta}")
                    p.wait_for_selector("h1")
                    p.wait_for_timeout(1800)
                    p.screenshot(path=str(carpeta / f"{pantalla}-{nombre}-{tema}.png"), full_page=True)
            finally:
                p.vigilante.verificar()
                ctx.close()
