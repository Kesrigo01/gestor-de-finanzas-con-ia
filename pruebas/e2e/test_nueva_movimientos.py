"""E2E de /nueva/movimientos: traslada de test_flujo, test_robustez, test_movil y test_clasificacion lo que
corresponde a la pantalla de movimientos. Datos sintéticos; la IA es siempre el proveedor falso.

`INTERFAZ_DIST` apunta a un compilado temporal (evita pisar `interfaz/dist`, que se comparte).
`CAPTURAS_DIR` guarda capturas de escritorio y de 360 px.
"""

import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from pruebas.api.helpers_ia import clasificador
from pruebas.e2e.ayudas import manual, sembrar_cuenta_y_perfil, transacciones

CAPTURAS = os.environ.get("CAPTURAS_DIR")
XSS1 = "<img src=x onerror=window.__xss_hit(1)>COMPRA SUPERMERCADO"
XSS2 = "<script>window.__xss_hit(2)</script> TIENDA"
LARGA = "COMPRA " + "DESCRIPCION_MUY_LARGA_SIN_ESPACIOS_" * 3
TABLA = "Movimientos, del más reciente al más antiguo"


@pytest.fixture(autouse=True)
def _compilado_temporal(monkeypatch):
    destino = os.environ.get("INTERFAZ_DIST")
    if destino:
        from app.web import rutas

        monkeypatch.setattr(rutas, "DIST", Path(destino))


def _capturar(p, nombre):
    if not CAPTURAS:
        return
    carpeta = Path(CAPTURAS)
    carpeta.mkdir(parents=True, exist_ok=True)
    original = p.viewport_size
    for etiqueta, ancho, alto in (("escritorio", 1280, 900), ("movil-360", 360, 740)):
        p.set_viewport_size({"width": ancho, "height": alto})
        p.wait_for_timeout(500)
        p.screenshot(path=str(carpeta / f"{nombre}-{etiqueta}.png"), full_page=True)
    p.set_viewport_size(original)


def _sin_desborde(p):
    p.set_viewport_size({"width": 360, "height": 740})
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), p.url
    p.set_viewport_size({"width": 1280, "height": 900})


def _ir(p, ruta="/movimientos"):
    p.goto(f"{p.base}/nueva{ruta}")
    expect(p.get_by_role("heading", level=1)).to_be_visible()


def _filas(p):
    return p.get_by_role("table", name=TABLA).locator("tbody tr")


def _avisos(p):
    return p.get_by_role("region", name="Avisos")


def _fila(p, texto):
    return _filas(p).filter(has_text=texto)


def test_flujo_de_movimientos(pagina, api):
    """test_flujo: hostiles como texto, categoría en línea, filtros, alta, edición y anulación."""
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    for fecha, imp, desc in (("2026-03-01", "-45000.00", XSS1), ("2026-03-02", "3000000.00", "PAGO NOMINA EMPRESA SA"),
                             ("2026-03-03", "-8500.50", "COMPRA CAFE CENTRAL"), ("2026-03-10", "-2000.00", XSS2),
                             ("2026-03-12", "-20000.00", "COMPRA LIBRERIA")):
        manual(api, cuenta, fecha, imp, desc)
    api.post("/transacciones", json={"cuenta_id": cuenta["id"], "fecha": "2026-03-04", "importe": "-500000.00",
                                     "descripcion": "PAGO TARJETA VISA", "tipo": "transferencia"})
    _ir(p)
    expect(_filas(p)).to_have_count(6)
    # el HTML hostil se muestra como texto, nunca como elemento
    assert p.get_by_role("table", name=TABLA).locator("img, script").count() == 0
    expect(p.get_by_role("table", name=TABLA)).to_contain_text(XSS2)
    # importes con la cadena del servidor formateada; transferencia sin categoría
    expect(_fila(p, "COMPRA CAFE CENTRAL")).to_contain_text("-$ 8.500,50")
    expect(_fila(p, "PAGO NOMINA")).to_contain_text("$ 3.000.000")
    transf = p.get_by_label("Categoría de «PAGO TARJETA VISA»")
    expect(transf).to_be_disabled()
    expect(transf.locator("option:checked")).to_have_text("No aplica")
    _capturar(p, "movimientos")

    # categoría en línea: se guarda, se anuncia y el foco se queda en el selector
    sel = p.get_by_label("Categoría de «COMPRA CAFE CENTRAL»")
    sel.select_option(label="Alimentación")
    expect(_avisos(p)).to_contain_text("Categoría actualizada. Se recordará para movimientos parecidos.")
    expect(_fila(p, "COMPRA CAFE CENTRAL")).to_contain_text("Manual")
    expect(sel).to_be_focused()
    p.reload()
    expect(p.get_by_label("Categoría de «COMPRA CAFE CENTRAL»").locator("option:checked")).to_have_text("Alimentación")

    # filtros: texto y limpiar
    p.get_by_label("Texto en la descripción").fill("cafe")
    p.get_by_role("button", name="Filtrar").click()
    expect(_filas(p)).to_have_count(1)
    p.get_by_role("button", name="Limpiar").click()
    expect(_filas(p)).to_have_count(6)
    # filtro por tipo (pestañas) y por «solo sin categoría»
    p.get_by_role("radio", name="Transferencias").check(force=True)
    p.get_by_role("button", name="Filtrar").click()
    expect(_filas(p)).to_have_count(1)
    expect(_filas(p)).to_contain_text("PAGO TARJETA VISA")
    p.get_by_role("button", name="Limpiar").click()
    p.get_by_label("Solo sin categoría").check()
    p.get_by_role("button", name="Filtrar").click()
    expect(_filas(p)).to_have_count(5)  # solo la cafetería está clasificada (la transferencia no lleva categoría)
    p.get_by_role("button", name="Limpiar").click()
    expect(_filas(p)).to_have_count(6)

    # alta en la hoja lateral: validación junto al campo y foco de retorno
    abrir = p.get_by_role("button", name="Agregar movimiento")
    abrir.click()
    d = p.get_by_role("dialog", name="Agregar movimiento")
    expect(d).to_be_visible()
    expect(d.get_by_label("Cuenta", exact=True)).to_be_focused()
    d.get_by_role("button", name="Guardar").click()
    expect(d.get_by_text("Elija una cuenta.")).to_be_visible()
    expect(d.get_by_text("Escriba una descripción.")).to_be_visible()
    expect(d.get_by_label("Cuenta", exact=True)).to_be_focused()  # foco al primer error
    d.get_by_label("Cuenta", exact=True).select_option(label="Cuenta Prueba")
    d.get_by_label("Fecha").fill("2026-03-15")
    d.get_by_label("Importe (COP)").fill("-12.000,00")
    d.get_by_label("Descripción").fill("Taxi")
    d.get_by_role("button", name="Guardar").click()
    expect(d.get_by_text("Use solo números, punto decimal")).to_be_visible()
    _capturar(p, "movimientos-hoja")
    d.get_by_label("Importe (COP)").fill("-12000.00")
    d.get_by_role("button", name="Guardar").click()
    expect(_avisos(p)).to_contain_text("Movimiento agregado.")
    expect(abrir).to_be_focused()
    expect(_filas(p)).to_have_count(7)

    # edición: la cuenta no se cambia
    p.get_by_role("button", name="Editar «Taxi»").click()
    d = p.get_by_role("dialog", name="Editar movimiento")
    expect(d.get_by_label("Cuenta", exact=True)).to_be_disabled()
    expect(d.get_by_label("Fecha")).to_be_focused()
    d.get_by_label("Importe (COP)").fill("-13000.00")
    d.get_by_role("button", name="Guardar").click()
    expect(_avisos(p)).to_contain_text("Movimiento actualizado.")
    expect(p.get_by_role("button", name="Editar «Taxi»")).to_be_focused()
    expect(_fila(p, "Taxi")).to_contain_text("-$ 13.000")

    # anular con confirmación: «Conservar» no hace nada; «Anular» sí
    p.get_by_role("button", name="Anular «Taxi»").click()
    c = p.get_by_role("dialog", name="Anular movimiento")
    expect(c).to_contain_text("¿Anular «Taxi» por -$ 13.000?")
    expect(c.get_by_role("button", name="Conservar")).to_be_focused()
    c.get_by_role("button", name="Conservar").click()
    expect(_filas(p)).to_have_count(7)
    p.get_by_role("button", name="Anular «Taxi»").click()
    p.get_by_role("button", name="Anular", exact=True).click()
    expect(_avisos(p)).to_contain_text("Movimiento anulado.")
    expect(_filas(p)).to_have_count(6)
    expect(p.locator('[data-accion="editar"]').first).to_be_focused()
    assert len(transacciones(api)) == 6
    assert p.vigilante.xss == []  # ningún HTML hostil se ejecutó
    _sin_desborde(p)


def test_hoja_pide_confirmacion_si_hay_borrador(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    manual(api, cuenta, "2026-03-01", "-1000.00", "COMPRA UNO")
    _ir(p)
    p.get_by_role("button", name="Editar «COMPRA UNO»").click()
    d = p.get_by_role("dialog", name="Editar movimiento")
    d.get_by_role("button", name="Cancelar").click()  # sin cambios: cierra directo
    expect(d).to_be_hidden()
    expect(p.get_by_role("button", name="Editar «COMPRA UNO»")).to_be_focused()
    p.get_by_role("button", name="Editar «COMPRA UNO»").click()
    d.get_by_label("Descripción").fill("COMPRA CAMBIADA")
    p.keyboard.press("Escape")  # con borrador: pregunta antes de perder lo escrito
    expect(d.get_by_text("Hay cambios sin guardar. ¿Descartarlos?")).to_be_visible()
    d.get_by_role("button", name="Seguir editando").click()
    expect(d.get_by_label("Descripción")).to_have_value("COMPRA CAMBIADA")
    d.get_by_role("button", name="Cancelar").click()
    d.get_by_role("button", name="Descartar cambios").click()
    expect(d).to_be_hidden()
    expect(_fila(p, "COMPRA UNO")).to_have_count(1)  # nada se guardó
    assert [t["descripcion"] for t in transacciones(api)] == ["COMPRA UNO"]


def test_estados_de_error_y_vacio_con_reintentar(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    p.route("**/api/v1/transacciones?*", lambda r: r.fulfill(
        status=500, content_type="application/problem+json",
        body=json.dumps({"codigo": "error_interno", "title": "Error interno"})))
    p.esperar(500, "GET", "/api/v1/transacciones", 1)
    _ir(p)
    expect(p.get_by_text("No se pudo cargar", exact=True)).to_be_visible()
    expect(p.get_by_role("alert").filter(has_text="error interno")).to_be_visible()
    p.unroute("**/api/v1/transacciones?*")
    p.get_by_role("button", name="Reintentar").click()
    expect(p.get_by_text("Todavía no hay movimientos", exact=True)).to_be_visible()
    expect(p.get_by_role("link", name="Importar CSV").first).to_be_visible()
    p.get_by_label("Texto en la descripción").fill("nada")
    p.get_by_role("button", name="Filtrar").click()
    expect(p.get_by_text("Ningún movimiento coincide", exact=True)).to_be_visible()


def test_anular_el_unico_de_la_ultima_pagina_retrocede(pagina, api):
    p = pagina
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    for i in range(26):
        manual(api, cuenta, f"2026-03-{i + 1:02d}", f"-{1000 + i}.00", f"MOV {i:02d}")
    _ir(p)
    expect(_filas(p)).to_have_count(25)
    p.get_by_role("button", name="Siguiente").click()
    expect(_filas(p)).to_have_count(1)
    expect(p.get_by_text("Página 2")).to_be_visible()
    p.get_by_role("button", name="Anular «MOV 00»").click()
    p.get_by_role("button", name="Anular", exact=True).click()
    expect(p.get_by_text("Página 1")).to_be_visible()
    expect(_filas(p)).to_have_count(25)
    expect(p.locator('[data-accion="editar"]').first).to_be_focused()
    assert len(transacciones(api)) == 25
    expect(p.get_by_role("button", name="Siguiente")).to_be_disabled()  # ya no hay segunda página


def test_cursores_de_25_ida_y_vuelta(pagina, api):
    p = pagina
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    for i in range(30):
        manual(api, cuenta, f"2026-03-{i + 1:02d}", f"-{1000 + i}.00", f"MOV {i:02d}")
    _ir(p)
    expect(_filas(p)).to_have_count(25)
    expect(p.get_by_role("button", name="Anterior")).to_be_disabled()
    p.get_by_role("button", name="Siguiente").click()
    expect(_filas(p)).to_have_count(5)
    expect(p.get_by_text("Página 2")).to_be_visible()
    expect(p.get_by_role("button", name="Siguiente")).to_be_disabled()
    p.get_by_role("button", name="Anterior").click()
    expect(_filas(p)).to_have_count(25)
    expect(p.get_by_text("Página 1")).to_be_visible()


def test_carrera_en_movimientos_gana_la_ultima_respuesta(pagina, api):
    """La respuesta lenta de un filtro anterior no pisa a la del filtro más reciente."""
    p = pagina
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    for nombre in ("ALFA", "BETA"):
        manual(api, cuenta, "2026-03-01", "-1000.00", f"MOV {nombre}")
    _ir(p)
    expect(_filas(p)).to_have_count(2)
    retenidas = []

    def retener_alfa(ruta):
        if "texto=ALFA" in ruta.request.url:
            retenidas.append(ruta)  # la primera respuesta queda en espera
        else:
            ruta.continue_()

    p.route("**/api/v1/transacciones?*", retener_alfa)
    p.get_by_label("Texto en la descripción").fill("ALFA")
    p.get_by_role("button", name="Filtrar").click()
    p.wait_for_timeout(300)
    assert len(retenidas) == 1, "la petición de ALFA debe quedar retenida"
    p.get_by_label("Texto en la descripción").fill("BETA")
    p.get_by_role("button", name="Filtrar").click()
    expect(_filas(p)).to_have_count(1)
    expect(p.get_by_role("table", name=TABLA)).to_contain_text("MOV BETA")
    retenidas[0].continue_()  # ahora llega, tarde, la respuesta de ALFA
    p.wait_for_timeout(800)
    expect(p.get_by_role("table", name=TABLA)).to_contain_text("MOV BETA")
    expect(p.get_by_role("table", name=TABLA)).not_to_contain_text("MOV ALFA")


def test_doble_envio_del_formulario_crea_un_solo_movimiento(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    _ir(p)
    posts = []

    def retener(ruta):
        if ruta.request.method == "POST":
            posts.append(ruta)  # el primer POST queda en espera
        else:
            ruta.continue_()

    p.route("**/api/v1/transacciones", retener)
    p.get_by_role("button", name="Agregar movimiento").click()
    d = p.get_by_role("dialog", name="Agregar movimiento")
    d.get_by_label("Cuenta", exact=True).select_option(label="Cuenta Prueba")
    d.get_by_label("Fecha").fill("2026-03-15")
    d.get_by_label("Importe (COP)").fill("-12000.00")
    d.get_by_label("Descripción").fill("Taxi")
    d.get_by_role("button", name="Guardar").click()
    expect(d.get_by_role("button", name="Guardar")).to_be_disabled()
    d.locator("form").evaluate("f => { f.requestSubmit(); f.requestSubmit(); }")  # intentos repetidos
    p.wait_for_timeout(300)
    assert len(posts) == 1
    posts[0].continue_()
    expect(_avisos(p)).to_contain_text("Movimiento agregado.")
    p.wait_for_timeout(300)
    assert len(transacciones(api)) == 1


def test_movimientos_a_360_px_sin_desplazar(pagina, api):
    """test_movil: fecha, descripción e importe se ven en cada fila dentro de los 360 px."""
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    manual(api, cuenta, "2026-03-01", "-1234567.89", LARGA)
    manual(api, cuenta, "2026-03-02", "-5000.00", "COMPRA DUDOSA MANUAL")
    _ir(p)
    filas = _filas(p)
    expect(filas).to_have_count(2)
    for i in range(filas.count()):
        for etiqueta in ("Fecha", "Descripción", "Importe", "Categoría", "Acciones"):
            celda = filas.nth(i).locator(f'td[data-label="{etiqueta}"]')
            expect(celda).to_be_visible()
            caja = celda.bounding_box()
            assert caja["x"] >= 0 and caja["x"] + caja["width"] <= 360, (i, etiqueta, caja)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    # la semántica de tabla se conserva aunque se apile
    tabla = p.get_by_role("table", name=TABLA)
    assert tabla.get_attribute("role") == "table"
    assert filas.first.get_attribute("role") == "row"
    assert p.get_by_role("table", name=TABLA).locator("thead th").first.get_attribute("role") == "columnheader"
    # botones de 44 px como mínimo
    caja = p.get_by_role("button", name="Editar «COMPRA DUDOSA MANUAL»").bounding_box()
    assert caja["height"] >= 43.5 and caja["width"] >= 43.5
    # la hoja de alta cabe y se puede cerrar a 360 px
    p.get_by_role("button", name="Agregar movimiento").click()
    d = p.get_by_role("dialog", name="Agregar movimiento")
    expect(d).to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    _capturar(p, "movimientos-hoja-movil")
    d.get_by_role("button", name="Cancelar").click()
    expect(d).to_be_hidden()


def test_origen_confianza_y_recordar_crean_regla(pagina, api):
    """test_clasificacion: origen y confianza visibles; corregir con «recordar» crea una regla; sin recordar, no."""
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    reglas_cat = {c["nombre"]: c["id"] for c in api.get("/categorias", params={"limite": 200}).json()["items"]}
    for desc in ("COMPRA SUPERMERCADO NORTE", "TIENDA PELIGROSA", "OTRA COSA", "UNA MAS"):
        manual(api, cuenta, "2026-03-05", "-12000.00", desc)
    api.post("/reglas", json={"patron": "supermercado", "tipo_patron": "contiene",
                              "categoria_id": reglas_cat["Alimentación"], "prioridad": 100, "aplicar_pendientes": True})
    _ir(p)
    expect(_fila(p, "COMPRA SUPERMERCADO NORTE")).to_contain_text("Regla · confianza 90 %")
    # con recordar (por defecto): se crea una regla
    p.get_by_label("Categoría de «TIENDA PELIGROSA»").select_option(label="Otros gastos")
    expect(_avisos(p)).to_contain_text("Se recordará")
    expect(_fila(p, "TIENDA PELIGROSA")).to_contain_text("Manual")
    reglas = api.get("/reglas").json()["items"]
    assert sorted(r["origen"] for r in reglas) == ["correccion", "usuario"]
    # sin recordar: la categoría se guarda y no nace ninguna regla
    p.get_by_label("Recordar mis correcciones de categoría").uncheck()
    p.get_by_label("Categoría de «OTRA COSA»").select_option(label="Otros gastos")
    expect(_avisos(p)).to_contain_text("Categoría actualizada.")
    expect(_fila(p, "OTRA COSA")).to_contain_text("Manual")
    assert len(api.get("/reglas").json()["items"]) == 2
    # la categoría de un tipo distinto no se ofrece: un gasto no lista categorías de ingreso
    ingresos = {c["nombre"] for c in api.get("/categorias", params={"limite": 200}).json()["items"] if c["naturaleza"] == "ingreso"}
    opciones = set(p.get_by_label("Categoría de «UNA MAS»").locator("option").all_inner_texts())
    assert not (ingresos & opciones)


def test_sugerencia_se_acepta_desde_movimientos(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    ia_falsa.por_defecto = clasificador({"TIENDA DUDOSA": ("Ropa", "baja")})
    t = manual(api_ia, cuenta, "2026-03-04", "-9000.00", "TIENDA DUDOSA 1234-5678")
    previa = api_ia.post("/clasificacion/previa", json={"ids": [t["id"]]}).json()
    aprob = {"textos": [{"texto": i["texto"], "naturaleza": i["naturaleza"]} for i in previa["items"]],
             "categorias": previa["categorias"]}
    r = api_ia.post("/clasificacion/ejecutar", json={"ids": [t["id"]], "usar_ia": True, **aprob})
    assert r.json()["sugeridas"] == 1
    _ir(p)
    fila = _fila(p, "TIENDA DUDOSA")
    expect(fila).to_contain_text("Sugerida: Ropa · confianza 40 %")
    expect(p.get_by_label("Categoría de «TIENDA DUDOSA 1234-5678»").locator("option:checked")).to_have_text("Sin categoría")
    _capturar(p, "movimientos-sugerencia")
    p.get_by_role("button", name="Aceptar la sugerencia Ropa para «TIENDA DUDOSA 1234-5678»").click()
    expect(_avisos(p)).to_contain_text("Sugerencia aceptada.")
    expect(_fila(p, "TIENDA DUDOSA")).to_contain_text("Manual")
    expect(p.get_by_label("Categoría de «TIENDA DUDOSA 1234-5678»")).to_be_focused()
    assert next(x for x in transacciones(api_ia) if x["id"] == t["id"])["origen_categoria"] == "manual"
    # filtro «solo con sugerencia»: ya no queda ninguna
    p.get_by_label("Solo con sugerencia").check()
    p.get_by_role("button", name="Filtrar").click()
    expect(p.get_by_text("Ningún movimiento coincide", exact=True)).to_be_visible()


def test_recarga_directa_atras_y_adelante(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    manual(api, cuenta, "2026-03-01", "-1000.00", "COMPRA UNO")
    _ir(p)
    p.reload()
    expect(_filas(p)).to_have_count(1)
    p.get_by_role("link", name="Importar CSV").first.click()
    expect(p).to_have_url(f"{p.base}/nueva/importar")
    p.go_back()
    expect(_filas(p)).to_have_count(1)
    p.go_forward()
    expect(p).to_have_url(f"{p.base}/nueva/importar")
