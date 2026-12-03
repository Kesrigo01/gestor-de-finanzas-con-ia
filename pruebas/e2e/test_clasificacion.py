"""E2E de la clasificación: reglas, correcciones, sugerencias, previa de envío y consumo de IA.

Datos sintéticos y proveedor falso: ningún texto sale de la prueba. Con `CAPTURAS_DIR` guarda
capturas de escritorio y de 360 px.
"""

import json
import os
from pathlib import Path

import httpx
from playwright.sync_api import expect

from pruebas.api.helpers_ia import clasificador
from pruebas.e2e.ayudas import csv_signo, manual, sembrar_cuenta_y_perfil, subir, transacciones

CAPTURAS = os.environ.get("CAPTURAS_DIR")
XSS = "<img src=x onerror=window.__xss_hit(7)>TIENDA PELIGROSA"


def _capturar(p, nombre):
    if not CAPTURAS:
        return
    carpeta = Path(CAPTURAS)
    carpeta.mkdir(parents=True, exist_ok=True)
    original = p.viewport_size
    for etiqueta, ancho, alto in (("escritorio", 1280, 900), ("movil-360", 360, 740)):
        p.set_viewport_size({"width": ancho, "height": alto})
        p.wait_for_timeout(400)
        p.screenshot(path=str(carpeta / f"{nombre}-{etiqueta}.png"), full_page=True)
    p.set_viewport_size(original)


def _sin_desborde(p):
    p.set_viewport_size({"width": 360, "height": 740})
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), p.url
    p.set_viewport_size({"width": 1280, "height": 900})


def _por_desc(api):
    return {t["descripcion"]: t for t in transacciones(api)}


def test_sin_ia_reglas_y_correcciones_funcionan_de_extremo_a_extremo(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    for desc in ("COMPRA SUPERMERCADO NORTE", "SUPERMERCADO SUR 99887", XSS):
        manual(api, cuenta, "2026-03-05", "-12000.00", desc)

    # Reglas: crear una por la interfaz; se aplica a los pendientes
    p.goto(f"{p.base}/reglas")
    expect(p.get_by_role("heading", name="Todavía no hay reglas")).to_be_visible()
    p.get_by_label("Texto a buscar").fill("supermercado")
    p.get_by_label("Categoría", exact=True).select_option(label="Alimentación (gasto)")
    p.get_by_role("button", name="Crear regla").click()
    expect(p.locator("#tabla tbody tr")).to_have_count(1)
    expect(p.locator("#tabla tbody tr").first).to_contain_text("SUPERMERCADO")
    expect(p.locator("#avisos")).to_contain_text("Clasificó 2 movimientos")
    p.esperar(409, "POST", "/api/v1/reglas")
    p.get_by_label("Texto a buscar").fill("supermercado")
    p.get_by_label("Categoría", exact=True).select_option(label="Alimentación (gasto)")
    p.get_by_role("button", name="Crear regla").click()
    expect(p.locator("#e-r-patron")).to_contain_text("Ya existe una regla")
    _sin_desborde(p)

    # Movimientos: origen y confianza visibles; corregir con «recordar» crea otra regla
    p.goto(f"{p.base}/movimientos")
    fila = p.locator("#tabla tbody tr", has_text="COMPRA SUPERMERCADO NORTE")
    expect(fila).to_contain_text("Regla · confianza 90 %")
    sel = p.locator("#tabla tbody tr", has_text="TIENDA PELIGROSA").get_by_label("Categoría de", exact=False)
    sel.select_option(label="Otros gastos")
    expect(p.locator("#avisos")).to_contain_text("Se recordará")
    expect(p.locator("#tabla tbody tr", has_text="TIENDA PELIGROSA")).to_contain_text("Manual")
    p.goto(f"{p.base}/reglas")
    expect(p.locator("#tabla tbody tr")).to_have_count(2)
    expect(p.locator("#tabla tbody tr").first).to_contain_text("De una corrección")  # precedencia: primero
    p.get_by_role("button", name="Desactivar la regla «SUPERMERCADO»").click()
    expect(p.locator("#tabla tbody tr", has_text="SUPERMERCADO").locator(".etiqueta")).to_have_text("Inactiva")
    p.get_by_role("button", name="Eliminar la regla «SUPERMERCADO»").click()
    p.get_by_role("button", name="Eliminar", exact=True).click()
    expect(p.locator("#tabla tbody tr")).to_have_count(1)
    assert _por_desc(api)["COMPRA SUPERMERCADO NORTE"]["origen_categoria"] == "regla"  # conserva categoría

    # Clasificación sin IA: estado apagado y nada se envía
    p.goto(f"{p.base}/clasificacion")
    expect(p.locator("#ia-estado")).to_contain_text("Deshabilitada")
    expect(p.locator("#ia-estado")).to_contain_text("IA está apagada")
    manual(api, cuenta, "2026-03-06", "-1000.00", "OTRA COSA")
    p.get_by_role("button", name="Preparar clasificación").click()
    expect(p.locator("#cla-previa")).to_be_visible()
    expect(p.locator("#cla-envio")).to_be_hidden()
    expect(p.get_by_role("button", name="Enviar los textos marcados y clasificar")).to_be_hidden()
    p.get_by_role("button", name="Clasificar solo con reglas").click()
    expect(p.locator("#cla-resultado")).to_contain_text("La IA no se usó")
    _sin_desborde(p)


def test_ia_previa_envio_sugerencias_y_consumo(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    ia_falsa.por_defecto = clasificador({
        "COMPRA CAFE CENTRAL": ("Alimentación", "alta"), "TIENDA DUDOSA": ("Ropa", "baja"),
        "COMPRA SUPERMERCADO NORTE": ("Alimentación", "media"),
    })
    # Importación: la previa muestra el texto saneado exacto y deja excluir
    contenido = csv_signo([
        ("01/03/2026", "COMPRA SUPERMERCADO NORTE 123456", "-45.000,00", ""),
        ("03/03/2026", "COMPRA CAFE CENTRAL ana@correo.com", "-8.500,50", ""),
        ("04/03/2026", "TIENDA DUDOSA 1234-5678", "-9.000,00", ""),
        ("05/03/2026", "COMPRA PRIVADA", "-1.000,00", ""),
        ("06/03/2026", "TRANSFERENCIA A PEDRO", "-2.000,00", "")])
    subir(p, contenido, perfil="Banco sintético (versión 1)")
    expect(p.locator("#envio-ia")).to_be_visible()
    textos = p.locator("#tabla-ia tbody tr td.desc").all_inner_texts()
    assert textos == ["COMPRA SUPERMERCADO NORTE", "COMPRA CAFE CENTRAL", "TIENDA DUDOSA", "COMPRA PRIVADA"]
    assert "ana@correo.com" not in p.locator("#envio-ia").inner_text()
    expect(p.locator("#ia-categorias")).to_contain_text("Alimentación (gasto)")
    expect(p.locator("#tabla-ia input:checked")).to_have_count(0)           # desmarcadas por defecto
    expect(p.get_by_role("button", name="Confirmar importación")).to_be_visible()
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    expect(p.get_by_role("button", name="Confirmar y enviar 4 textos a la IA")).to_be_visible()
    p.get_by_label("Enviar el texto de la fila 4").uncheck()
    expect(p.get_by_role("button", name="Confirmar y enviar 3 textos a la IA")).to_be_visible()
    expect(p.locator("#ia-resumen")).to_contain_text("3 textos marcados de 4")
    _capturar(p, "previa-importacion")
    p.get_by_role("button", name="Confirmar y enviar 3 textos a la IA").click()
    expect(p.locator("#paso-4")).to_be_visible()
    expect(p.locator("#resultado-clasificacion")).to_contain_text("La IA clasificó los textos enviados")
    enviados = [i["texto"] for s in ia_falsa.solicitudes for i in json.loads(s.usuario)["items"]]
    assert sorted(enviados) == ["COMPRA CAFE CENTRAL", "COMPRA SUPERMERCADO NORTE", "TIENDA DUDOSA"]
    por = _por_desc(api_ia)
    assert por["COMPRA CAFE CENTRAL ana@correo.com"]["origen_categoria"] == "ia"
    assert por["COMPRA PRIVADA"]["categoria_id"] is None            # excluida: no se envió
    assert por["TIENDA DUDOSA 1234-5678"]["categoria_sugerida_id"] is not None

    # Sugerencias y consumo
    p.goto(f"{p.base}/clasificacion")
    expect(p.locator("#ia-estado")).to_contain_text("Activa")
    expect(p.locator("#ia-estado")).to_contain_text("US$")
    expect(p.locator("#sug-tabla tbody tr")).to_have_count(1)
    expect(p.locator("#sug-tabla tbody tr")).to_contain_text("Ropa")
    _capturar(p, "sugerencias-y-consumo")

    # Previa de envío desde la acción explícita: texto exacto, con casillas
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", XSS)
    manual(api_ia, cuenta, "2026-03-11", "-4000.00", "COMPRA PRIVADA 55555 maria@x.com")
    p.reload()
    p.get_by_role("button", name="Preparar clasificación").click()
    expect(p.locator("#cla-envio")).to_be_visible()
    expect(p.locator("#cla-tabla input:checked")).to_have_count(0)          # nada marcado por defecto
    expect(p.get_by_role("button", name="Marque al menos un texto para enviar")).to_be_disabled()
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    filas = p.locator("#cla-tabla tbody tr td.desc").all_inner_texts()
    assert "COMPRA PRIVADA" in filas and not any("@" in t or "55555" in t for t in filas)
    assert any("TIENDA PELIGROSA" in t for t in filas)              # el HTML se muestra como texto
    expect(p.get_by_role("button", name="Enviar 2 textos marcados y clasificar")).to_be_visible()
    expect(p.locator("#cla-categorias")).to_contain_text("Alimentación (gasto)")   # también se muestran
    p.get_by_label("Enviar «COMPRA PRIVADA»").uncheck()
    expect(p.get_by_role("button", name="Enviar 1 texto marcado y clasificar")).to_be_visible()
    _capturar(p, "previa-envio")
    antes = len(ia_falsa.solicitudes)
    p.get_by_role("button", name="Enviar 1 texto marcado y clasificar").click()
    expect(p.locator("#cla-resultado")).to_contain_text("Resultado")
    assert len(ia_falsa.solicitudes) == antes + 1
    ultimo = [i["texto"] for i in json.loads(ia_falsa.solicitudes[-1].usuario)["items"]]
    assert ultimo == [t for t in ultimo if "PELIGROSA" in t] and len(ultimo) == 1

    # Aceptar la sugerencia la convierte en corrección manual y crea la regla
    p.get_by_role("button", name="Aceptar la sugerencia Ropa para «TIENDA DUDOSA 1234-5678»").click()
    expect(p.locator("#sug-estado")).to_contain_text("No hay sugerencias")
    assert _por_desc(api_ia)["TIENDA DUDOSA 1234-5678"]["origen_categoria"] == "manual"
    p.goto(f"{p.base}/reglas")
    expect(p.locator("#tabla tbody tr", has_text="TIENDA DUDOSA")).to_contain_text("De una corrección")
    p.wait_for_load_state("networkidle")
    _capturar(p, "reglas")
    for ruta in ("/reglas", "/clasificacion", "/privacidad", "/movimientos", "/importar"):
        p.goto(f"{p.base}{ruta}")
        p.wait_for_load_state("networkidle")  # sin peticiones en vuelo al salir de la página
        _sin_desborde(p)
    assert not p.vigilante.xss


def test_confirmar_sin_tocar_nada_no_envia_nada(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    sembrar_cuenta_y_perfil(api_ia)
    ia_falsa.por_defecto = clasificador({})
    subir(p, csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", ""),
                        ("02/03/2026", "COMPRA DOS", "-2.000,00", "")]), perfil="Banco sintético (versión 1)")
    expect(p.locator("#envio-ia")).to_be_visible()
    expect(p.locator("#tabla-ia input:checked")).to_have_count(0)
    p.get_by_role("button", name="Confirmar importación").click()          # sin marcar nada
    expect(p.locator("#paso-4")).to_be_visible()
    expect(p.locator("#resultado-clasificacion")).to_contain_text("2 textos no se enviaron a la IA por no estar aprobados")
    assert ia_falsa.solicitudes == []
    assert len(transacciones(api_ia)) == 2


def test_privacidad_oculta_palabras_y_la_previa_lo_refleja(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    cuenta, _ = sembrar_cuenta_y_perfil(api_ia)
    api_ia.post("/categorias", json={"nombre": "Gastos de Maria", "naturaleza": "gasto"})
    manual(api_ia, cuenta, "2026-03-10", "-3000.00", "TIENDA Juan Perez Centro")
    p.goto(f"{p.base}/privacidad")
    p.get_by_label("Palabras o frases a ocultar").fill("Juan Perez\nM.A.R.I.A")
    p.get_by_role("button", name="Guardar").click()
    expect(p.locator("#avisos")).to_contain_text("Guardado")
    p.get_by_label("Palabras o frases a ocultar").fill("x")
    p.get_by_role("button", name="Guardar").click()
    expect(p.locator("#e-p-palabras")).to_contain_text("de 2 a 60 caracteres")
    p.reload()
    expect(p.get_by_label("Palabras o frases a ocultar")).to_have_value("Juan Perez\nM.A.R.I.A")
    _capturar(p, "privacidad")
    p.goto(f"{p.base}/clasificacion")
    p.get_by_role("button", name="Preparar clasificación").click()
    expect(p.locator("#cla-tabla tbody td.desc")).to_have_text(["TIENDA CENTRO"])
    expect(p.locator("#cla-categorias")).not_to_contain_text("Maria")
    expect(p.locator("#cla-cat-omitidas")).to_contain_text("1 categoría no se envía")
    _capturar(p, "privacidad-previa")


def test_aviso_al_80_por_ciento_y_tope_agotado(navegador, limpia, ia_falsa):
    from pruebas.e2e.conftest import _servidor, nueva_pagina

    ia_falsa.tokens_entrada, ia_falsa.tokens_salida = 3000, 1800   # 0,0012 USD por llamada
    gen = _servidor(limpia, ia_falsa, ia_habilitada=True, ia_tope_usd_mensual="0.0015",
                    ia_espera_reintento_segundos=0)
    base = next(gen)
    p = nueva_pagina(navegador)
    try:
        p.goto(f"{base}/clasificacion")
        expect(p.locator("#ia-estado")).to_contain_text("Activa")
        ia_falsa.por_defecto = clasificador({})
        api = httpx.Client(base_url=f"{base}/api/v1", headers={"Origin": base, "X-App-Request": "1"})
        cuenta = api.post("/cuentas", json={"nombre": "C", "tipo": "ahorros"}).json()
        t1 = manual(api, cuenta, "2026-03-01", "-1000.00", "COMERCIO UNICO")
        pv = api.post("/clasificacion/previa", json={"ids": [t1["id"]]}).json()
        aprob = {"textos": [{"texto": i["texto"], "naturaleza": i["naturaleza"]} for i in pv["items"]],
                 "categorias": pv["categorias"]}
        r = api.post("/clasificacion/ejecutar", json={"ids": [t1["id"]], "usar_ia": True, **aprob})
        assert r.json()["ia_estado"] == "usada"          # gasta 0,0012 de 0,0015: 80 %
        p.reload()
        expect(p.locator("#ia-estado")).to_contain_text("Ya usó el 80 % del tope")
        _capturar(p, "consumo-aviso")
        manual(api, cuenta, "2026-03-02", "-1000.00", "COMERCIO DOS")
        p.get_by_role("button", name="Preparar clasificación").click()
        p.get_by_role("button", name="Marcar todos", exact=True).click()
        p.get_by_role("button", name="Enviar 1 texto marcado y clasificar").click()
        expect(p.locator("#cla-resultado")).to_contain_text("Se alcanzó el tope mensual")
        api.close()
        p.vigilante.verificar()
    finally:
        p.context.close()
        try:
            next(gen)
        except StopIteration:
            pass
