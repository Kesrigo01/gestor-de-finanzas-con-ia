"""E2E de /nueva/reglas, /nueva/clasificacion y /nueva/ajustes: traslada de test_clasificacion, test_robustez y test_flujo
lo que corresponde a estas pantallas, con las reglas de privacidad de la previa de envío. Datos sintéticos; la IA es
siempre el proveedor falso.

`INTERFAZ_DIST` apunta a un compilado temporal. `CAPTURAS_DIR` guarda capturas de escritorio y de 360 px.
"""

import json
import os
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect

from pruebas.api.helpers_ia import clasificador
from pruebas.e2e.ayudas import manual, sembrar_cuenta_y_perfil, transacciones

CAPTURAS = os.environ.get("CAPTURAS_DIR")
XSS = "<img src=x onerror=window.__xss_hit(7)>TIENDA PELIGROSA"
TABLA_REGLAS = "Reglas de clasificación, en orden de precedencia"
TABLA_ENVIO = "Textos que se enviarían a la IA"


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


def _ir(p, ruta):
    p.goto(f"{p.base}/nueva{ruta}")
    expect(p.get_by_role("heading", level=1)).to_be_visible()


def _avisos(p):
    return p.get_by_role("region", name="Avisos")


def _por_desc(api):
    return {t["descripcion"]: t for t in transacciones(api)}


def _filas_reglas(p):
    return p.get_by_role("table", name=TABLA_REGLAS).locator("tbody tr")


def _preparar(p):
    p.get_by_role("button", name="Preparar clasificación").click()


def _error_servidor(ruta):
    ruta.fulfill(status=500, content_type="application/problem+json",
                 body=json.dumps({"codigo": "error_interno", "title": "Error interno"}))


# ---- reglas

def test_reglas_crear_aplicar_precedencia_desactivar_y_eliminar(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    for desc in ("COMPRA SUPERMERCADO NORTE", "SUPERMERCADO SUR 99887", XSS):
        manual(api, cuenta, "2026-03-05", "-12000.00", desc)
    _ir(p, "/reglas")
    expect(p.get_by_text("Todavía no hay reglas", exact=True)).to_be_visible()
    # validación junto al campo
    p.get_by_role("button", name="Crear regla").click()
    expect(p.get_by_text("Escriba el texto a buscar.")).to_be_visible()
    expect(p.get_by_text("Elija una categoría.")).to_be_visible()
    expect(p.get_by_label("Texto a buscar")).to_be_focused()
    p.get_by_label("Texto a buscar").fill("supermercado")
    p.get_by_label("Categoría", exact=True).select_option(label="Alimentación (gasto)")
    p.get_by_role("button", name="Crear regla").click()
    expect(_filas_reglas(p)).to_have_count(1)
    expect(_filas_reglas(p).first).to_contain_text("SUPERMERCADO")
    expect(_avisos(p)).to_contain_text("Clasificó 2 movimientos")
    expect(p.get_by_role("button", name="Desactivar la regla «SUPERMERCADO»")).to_be_focused()
    # regla repetida
    p.esperar(409, "POST", "/api/v1/reglas")
    p.get_by_label("Texto a buscar").fill("supermercado")
    p.get_by_label("Categoría", exact=True).select_option(label="Alimentación (gasto)")
    p.get_by_role("button", name="Crear regla").click()
    expect(p.get_by_text("Ya existe una regla con ese patrón.")).to_be_visible()
    expect(p.get_by_label("Texto a buscar")).to_be_focused()
    _capturar(p, "reglas")
    _sin_desborde(p)

    # una corrección desde movimientos crea otra regla, y va primero (precedencia)
    _ir(p, "/movimientos")
    p.get_by_label("Categoría de «COMPRA SUPERMERCADO NORTE»").wait_for()
    fila = p.get_by_role("table").locator("tbody tr", has_text="TIENDA PELIGROSA")
    fila.get_by_label("Categoría de", exact=False).select_option(label="Otros gastos")
    expect(_avisos(p)).to_contain_text("Se recordará")
    p.wait_for_load_state("networkidle")  # sin peticiones en vuelo al salir de la página
    _ir(p, "/reglas")
    expect(_filas_reglas(p)).to_have_count(2)
    expect(_filas_reglas(p).first).to_contain_text("De una corrección")
    expect(_filas_reglas(p).last).to_contain_text("Creada por usted")
    p.get_by_role("button", name="Desactivar la regla «SUPERMERCADO»").click()
    expect(_filas_reglas(p).filter(has_text="SUPERMERCADO").locator("[data-etiqueta]")).to_have_text("Inactiva")
    expect(p.get_by_role("button", name="Activar la regla «SUPERMERCADO»")).to_be_focused()
    # eliminar con confirmación: «Conservar» no borra
    p.get_by_role("button", name="Eliminar la regla «SUPERMERCADO»").click()
    c = p.get_by_role("dialog", name="Eliminar regla")
    expect(c).to_contain_text("¿Eliminar la regla «SUPERMERCADO»?")
    expect(c.get_by_role("button", name="Conservar")).to_be_focused()
    c.get_by_role("button", name="Conservar").click()
    expect(_filas_reglas(p)).to_have_count(2)
    p.get_by_role("button", name="Eliminar la regla «SUPERMERCADO»").click()
    p.get_by_role("button", name="Eliminar", exact=True).click()
    expect(_filas_reglas(p)).to_have_count(1)
    expect(_avisos(p)).to_contain_text("Regla eliminada.")
    assert _por_desc(api)["COMPRA SUPERMERCADO NORTE"]["origen_categoria"] == "regla"  # conserva categoría
    assert p.vigilante.xss == []


def test_reglas_error_de_carga_con_reintentar_y_360(pagina, api):
    p = pagina
    p.route("**/api/v1/reglas*", _error_servidor)
    p.esperar(500, "GET", "/api/v1/reglas", 1)
    _ir(p, "/reglas")
    expect(p.get_by_text("No se pudo cargar", exact=True)).to_be_visible()
    p.unroute("**/api/v1/reglas*")
    p.get_by_role("button", name="Reintentar").click()
    expect(p.get_by_text("Todavía no hay reglas", exact=True)).to_be_visible()
    api.post("/reglas", json={"patron": "cafe", "tipo_patron": "contiene", "prioridad": 100, "aplicar_pendientes": False,
                              "categoria_id": next(c["id"] for c in api.get("/categorias", params={"limite": 200}).json()["items"]
                                                   if c["nombre"] == "Alimentación")})
    p.reload()
    p.set_viewport_size({"width": 360, "height": 740})
    fila = _filas_reglas(p).first
    for etiqueta in ("Texto", "Coincidencia", "Categoría", "Origen", "Estado", "Acciones"):
        celda = fila.locator(f'[data-label="{etiqueta}"]')
        expect(celda).to_be_visible()
        caja = celda.bounding_box()
        assert caja["x"] >= 0 and caja["x"] + caja["width"] <= 360, (etiqueta, caja)
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


# ---- clasificación

def test_sin_ia_clasifica_solo_con_reglas(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    api.post("/reglas", json={"patron": "supermercado", "tipo_patron": "contiene", "prioridad": 100, "aplicar_pendientes": False,
                              "categoria_id": next(c["id"] for c in api.get("/categorias", params={"limite": 200}).json()["items"]
                                                   if c["nombre"] == "Alimentación")})
    manual(api, cuenta, "2026-03-06", "-1000.00", "COMPRA SUPERMERCADO NORTE")
    manual(api, cuenta, "2026-03-07", "-1000.00", "OTRA COSA")
    _ir(p, "/clasificacion")
    estado = p.get_by_test_id("ia-estado")
    expect(estado).to_contain_text("Deshabilitada")
    expect(p.get_by_text("IA está apagada")).to_be_visible()
    expect(p.get_by_text("No hay sugerencias", exact=True)).to_be_visible()
    _preparar(p)
    expect(p.get_by_role("region", name="Previa de la clasificación")).to_be_visible()
    expect(p.get_by_role("heading", name="Textos que saldrían de su equipo hacia la IA")).to_have_count(0)
    expect(p.get_by_role("button", name="Enviar", exact=False).filter(has_text="clasificar")).to_have_count(0)
    p.get_by_role("button", name="Clasificar solo con reglas").click()
    expect(p.get_by_test_id("cla-resultado")).to_contain_text("La IA no se usó")
    expect(p.get_by_test_id("cla-resultado")).to_be_focused()
    assert _por_desc(api)["COMPRA SUPERMERCADO NORTE"]["origen_categoria"] == "regla"
    _capturar(p, "clasificacion-sin-ia")
    _sin_desborde(p)


def test_nada_por_clasificar(pagina, api):
    p = pagina
    sembrar_cuenta_y_perfil(api)
    _ir(p, "/clasificacion")
    _preparar(p)
    expect(p.get_by_text("No hay nada por clasificar", exact=True)).to_be_visible()


def test_ia_previa_exacta_sugerencias_y_consumo(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    ia_falsa.por_defecto = clasificador({"TIENDA DUDOSA": ("Ropa", "baja")})
    t = manual(api_ia, cuenta, "2026-03-04", "-9000.00", "TIENDA DUDOSA 1234-5678")
    previa = api_ia.post("/clasificacion/previa", json={"ids": [t["id"]]}).json()
    api_ia.post("/clasificacion/ejecutar", json={
        "ids": [t["id"]], "usar_ia": True, "categorias": previa["categorias"],
        "textos": [{"texto": i["texto"], "naturaleza": i["naturaleza"]} for i in previa["items"]]})
    _ir(p, "/clasificacion")
    expect(p.get_by_test_id("ia-estado")).to_contain_text("Activa")
    expect(p.get_by_test_id("ia-estado")).to_contain_text("US$")
    sug = p.get_by_role("table", name="Movimientos con una categoría sugerida").locator("tbody tr")
    expect(sug).to_have_count(1)
    expect(sug).to_contain_text("Ropa")
    expect(sug).to_contain_text("Confianza 40 %")
    _capturar(p, "clasificacion-sugerencias-consumo")

    # previa de envío: texto exacto, casillas desmarcadas, botón deshabilitado y que dice cuántos
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", XSS)
    manual(api_ia, cuenta, "2026-03-11", "-4000.00", "COMPRA PRIVADA 55555 maria@x.com")
    p.reload()
    _preparar(p)
    envio = p.get_by_role("heading", name="Textos que saldrían de su equipo hacia la IA")
    expect(envio).to_be_visible()
    tabla = p.get_by_role("table", name=TABLA_ENVIO)
    expect(tabla.locator("input:checked")).to_have_count(0)  # nada marcado por defecto
    expect(p.get_by_role("button", name="Marque al menos un texto para enviar")).to_be_disabled()
    expect(p.get_by_role("button", name="Clasificar solo con reglas")).to_be_enabled()
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    filas = tabla.locator("tbody td[data-label='Texto']").all_inner_texts()
    assert "COMPRA PRIVADA" in filas and not any("@" in x or "55555" in x for x in filas)
    assert any("TIENDA PELIGROSA" in x for x in filas)  # el HTML se muestra como texto
    assert tabla.locator("img").count() == 0
    expect(p.get_by_role("button", name="Enviar 2 textos marcados y clasificar")).to_be_visible()
    expect(p.get_by_test_id("cla-categorias")).to_contain_text("Alimentación (gasto)")  # las categorías también se muestran
    p.get_by_label("Enviar «COMPRA PRIVADA»").uncheck()
    expect(p.get_by_role("button", name="Enviar 1 texto marcado y clasificar")).to_be_visible()
    _capturar(p, "clasificacion-previa-envio")
    antes = len(ia_falsa.solicitudes)
    p.get_by_role("button", name="Enviar 1 texto marcado y clasificar").click()
    expect(p.get_by_test_id("cla-resultado")).to_contain_text("Resultado")
    assert len(ia_falsa.solicitudes) == antes + 1
    ultimo = [i["texto"] for i in json.loads(ia_falsa.solicitudes[-1].usuario)["items"]]
    assert len(ultimo) == 1 and "PELIGROSA" in ultimo[0]  # la IA recibe solo lo mostrado y marcado
    # la categoría enviada es la lista mostrada
    cats = {c["nombre"] for c in json.loads(ia_falsa.solicitudes[-1].usuario)["categorias"]}
    assert "Alimentación" in cats
    # la previa se gastó: no queda lista ni botones
    expect(p.get_by_role("region", name="Previa de la clasificación")).to_have_count(0)

    # aceptar la sugerencia la convierte en corrección manual y crea la regla
    p.get_by_role("button", name="Aceptar la sugerencia Ropa para «TIENDA DUDOSA 1234-5678»").click()
    expect(p.get_by_text("No hay sugerencias", exact=True)).to_be_visible()
    assert _por_desc(api_ia)["TIENDA DUDOSA 1234-5678"]["origen_categoria"] == "manual"
    _ir(p, "/reglas")
    expect(_filas_reglas(p).filter(has_text="TIENDA DUDOSA")).to_contain_text("De una corrección")
    assert not p.vigilante.xss


def test_cambiar_la_reclasificacion_invalida_la_previa(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", "TIENDA UNO")
    _ir(p, "/clasificacion")
    _preparar(p)
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    expect(p.get_by_role("button", name="Enviar 1 texto marcado y clasificar")).to_be_visible()
    p.get_by_label("También volver a clasificar").check()  # invalida la previa y lo marcado
    expect(p.get_by_role("region", name="Previa de la clasificación")).to_have_count(0)
    _preparar(p)
    expect(p.get_by_role("button", name="Marque al menos un texto para enviar")).to_be_disabled()  # sin casillas heredadas
    assert ia_falsa.solicitudes == []


def test_al_salir_de_la_pantalla_se_borra_la_previa(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", "TIENDA UNO")
    _ir(p, "/clasificacion")
    _preparar(p)
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    p.get_by_role("link", name="Ajustes").first.click()
    expect(p.get_by_role("heading", name="Palabras ocultas")).to_be_visible()
    p.go_back()
    expect(p.get_by_role("heading", name="Clasificar movimientos pendientes")).to_be_visible()
    expect(p.get_by_role("region", name="Previa de la clasificación")).to_have_count(0)
    assert ia_falsa.solicitudes == []


def test_si_falla_el_consumo_o_la_previa_no_se_envia_nada(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", "TIENDA UNO")
    ejecutadas = []
    p.on("request", lambda r: ejecutadas.append(r.url) if r.url.endswith("/clasificacion/ejecutar") else None)
    _ir(p, "/clasificacion")
    expect(p.get_by_test_id("ia-estado")).to_contain_text("Activa")
    # falla el consumo al preparar (el de la carga ya funcionó)
    p.route("**/api/v1/ia/consumo*", _error_servidor)
    p.esperar(500, "GET", "/api/v1/ia/consumo", 1)
    _preparar(p)
    expect(p.get_by_text("No se envió nada.")).to_be_visible()
    expect(p.get_by_role("region", name="Previa de la clasificación")).to_have_count(0)
    p.unroute("**/api/v1/ia/consumo*")
    # falla la previa
    p.route("**/api/v1/clasificacion/previa", _error_servidor)
    p.esperar(500, "POST", "/api/v1/clasificacion/previa", 1)
    p.get_by_role("button", name="Reintentar").click()
    expect(p.get_by_text("No se envió nada.")).to_be_visible()
    expect(p.get_by_role("region", name="Previa de la clasificación")).to_have_count(0)
    p.unroute("**/api/v1/clasificacion/previa")
    # al recuperarse, Reintentar prepara de verdad y las casillas siguen desmarcadas
    p.get_by_role("button", name="Reintentar").click()
    expect(p.get_by_role("button", name="Marque al menos un texto para enviar")).to_be_disabled()
    assert ejecutadas == [] and ia_falsa.solicitudes == []


def test_previa_lenta_descartada_si_cambia_la_reclasificacion(pagina_ia, api_ia):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", "TIENDA UNO")
    _ir(p, "/clasificacion")
    retenidas = []
    p.route("**/api/v1/clasificacion/previa", lambda r: retenidas.append(r) if not retenidas else r.continue_())
    _preparar(p)
    p.wait_for_timeout(400)
    assert len(retenidas) == 1
    p.get_by_label("También volver a clasificar").check()
    retenidas[0].continue_()  # llega tarde: la previa ya no vale
    p.wait_for_timeout(600)
    expect(p.get_by_role("region", name="Previa de la clasificación")).to_have_count(0)


def test_solo_reglas_y_envio_no_corren_a_la_vez_ni_se_duplican(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", "TIENDA UNO")
    ia_falsa.por_defecto = clasificador({})
    _ir(p, "/clasificacion")
    _preparar(p)
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    retenidas = []
    p.route("**/api/v1/clasificacion/ejecutar", lambda r: retenidas.append(r) if not retenidas else r.continue_())
    envio = p.get_by_role("button", name="Enviar 1 texto marcado y clasificar")
    envio.click()
    expect(p.get_by_role("button", name="Clasificar solo con reglas")).to_be_disabled()
    expect(envio).to_be_disabled()
    envio.evaluate("b => { b.disabled = false; b.click(); b.click(); }")  # intento de doble envío
    p.wait_for_timeout(300)
    assert len(retenidas) == 1
    cuerpo = json.loads(retenidas[0].request.post_data)
    assert cuerpo["usar_ia"] is True and [t["texto"] for t in cuerpo["textos"]] == ["TIENDA UNO"]
    assert cuerpo["categorias"], "las categorías mostradas viajan con los textos aprobados"
    retenidas[0].continue_()
    expect(p.get_by_test_id("cla-resultado")).to_be_visible()
    assert len(ia_falsa.solicitudes) == 1


def test_aviso_al_80_por_ciento_y_tope_agotado(navegador, limpia, ia_falsa):
    from pruebas.e2e.conftest import _servidor, nueva_pagina

    ia_falsa.tokens_entrada, ia_falsa.tokens_salida = 3000, 1800  # 0,0012 USD por llamada
    gen = _servidor(limpia, ia_falsa, ia_habilitada=True, ia_tope_usd_mensual="0.0015", ia_espera_reintento_segundos=0)
    base = next(gen)
    p = nueva_pagina(navegador)
    try:
        p.goto(f"{base}/nueva/clasificacion")
        expect(p.get_by_test_id("ia-estado")).to_contain_text("Activa")
        ia_falsa.por_defecto = clasificador({})
        api = httpx.Client(base_url=f"{base}/api/v1", headers={"Origin": base, "X-App-Request": "1"})
        cuenta = api.post("/cuentas", json={"nombre": "C", "tipo": "ahorros"}).json()
        t1 = manual(api, cuenta, "2026-03-01", "-1000.00", "COMERCIO UNICO")
        pv = api.post("/clasificacion/previa", json={"ids": [t1["id"]]}).json()
        aprob = {"textos": [{"texto": i["texto"], "naturaleza": i["naturaleza"]} for i in pv["items"]], "categorias": pv["categorias"]}
        r = api.post("/clasificacion/ejecutar", json={"ids": [t1["id"]], "usar_ia": True, **aprob})
        assert r.json()["ia_estado"] == "usada"  # gasta 0,0012 de 0,0015: 80 %
        p.reload()
        expect(p.get_by_text("Ya usó el 80 % del tope")).to_be_visible()
        _capturar(p, "clasificacion-aviso-80")
        manual(api, cuenta, "2026-03-02", "-1000.00", "COMERCIO DOS")
        _preparar(p)
        p.get_by_role("button", name="Marcar todos", exact=True).click()
        p.get_by_role("button", name="Enviar 1 texto marcado y clasificar").click()
        expect(p.get_by_test_id("cla-resultado")).to_contain_text("Se alcanzó el tope mensual")
        api.close()
        p.vigilante.verificar()
    finally:
        p.context.close()
        try:
            next(gen)
        except StopIteration:
            pass


# ---- ajustes

def test_ajustes_palabras_ocultas_apariencia_y_estado_de_ia(pagina_ia, api_ia):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    api_ia.post("/categorias", json={"nombre": "Gastos de Maria", "naturaleza": "gasto"})
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", "TIENDA Juan Perez Centro")
    _ir(p, "/ajustes")
    palabras = p.get_by_label("Palabras o frases a ocultar")
    palabras.fill("Juan Perez\nM.A.R.I.A")
    expect(p.get_by_text("Hay cambios sin guardar.")).to_be_visible()
    p.get_by_role("button", name="Guardar").click()
    expect(_avisos(p)).to_contain_text("Guardado. Se aplica a los próximos envíos.")
    expect(p.get_by_text("Hay cambios sin guardar.")).to_have_count(0)
    palabras.fill("x")
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_role("alert").filter(has_text="de 2 a 60 caracteres")).to_be_visible()
    expect(palabras).to_be_focused()
    palabras.fill("Juan Perez\nM.A.R.I.A\n" + "\n".join(f"palabra{i}" for i in range(100)))
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Máximo 100 líneas.")).to_be_visible()
    p.get_by_role("button", name="Descartar cambios").click()
    expect(palabras).to_have_value("Juan Perez\nM.A.R.I.A")
    p.reload()
    expect(p.get_by_label("Palabras o frases a ocultar")).to_have_value("Juan Perez\nM.A.R.I.A")
    # apariencia: tema y paleta del dispositivo
    p.get_by_text("Oscuro", exact=True).click()
    expect(p.locator("html")).to_have_attribute("data-theme", "dark")
    p.get_by_text("Salvia", exact=True).click()
    expect(p.locator("html")).to_have_attribute("data-palette", "sage")
    # estado de la IA, de solo lectura
    expect(p.get_by_test_id("ia-estado")).to_contain_text("Activa")
    expect(p.get_by_test_id("ia-estado")).to_contain_text("US$")
    _capturar(p, "ajustes")
    # la previa de clasificación refleja las palabras ocultas
    _ir(p, "/clasificacion")
    _preparar(p)
    expect(p.get_by_role("table", name=TABLA_ENVIO).locator("tbody td[data-label='Texto']")).to_have_text(["TIENDA CENTRO"])
    expect(p.get_by_test_id("cla-categorias")).not_to_contain_text("Maria")
    expect(p.get_by_text("1 categoría no se envía")).to_be_visible()
    _capturar(p, "clasificacion-palabras-ocultas")


def test_ajustes_error_de_carga_con_reintentar(pagina):
    p = pagina
    p.route("**/api/v1/ajustes/privacidad", _error_servidor)
    p.esperar(500, "GET", "/api/v1/ajustes/privacidad", 1)
    _ir(p, "/ajustes")
    expect(p.get_by_text("No se pudo cargar", exact=True)).to_be_visible()
    p.unroute("**/api/v1/ajustes/privacidad")
    p.get_by_role("button", name="Reintentar").click()
    expect(p.get_by_label("Palabras o frases a ocultar")).to_be_visible()
    _sin_desborde(p)
