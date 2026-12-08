"""E2E de /nueva/importar: traslada de test_flujo, test_importacion_casos, test_movil, test_robustez y test_clasificacion
lo que corresponde al asistente de importación. Datos sintéticos; la IA es siempre el proveedor falso.

`INTERFAZ_DIST` apunta a un compilado temporal. `CAPTURAS_DIR` guarda capturas de escritorio y de 360 px.
"""

import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from pruebas.api.helpers_ia import clasificador
from pruebas.datos.csvs import CABECERA, PERFIL_SIGNO
from pruebas.e2e.ayudas import csv_signo, manual, sembrar_cuenta_y_perfil, transacciones

CAPTURAS = os.environ.get("CAPTURAS_DIR")
P1 = "Banco sintético (versión 1)"
XSS1 = "<img src=x onerror=window.__xss_hit(1)>COMPRA SUPERMERCADO"
XSS2 = "<script>window.__xss_hit(2)</script> TIENDA"
LARGA = "COMPRA " + "DESCRIPCION_MUY_LARGA_SIN_ESPACIOS_" * 3
TABLA_IA = "Textos que se enviarían a la IA, uno por fila de la previa"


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


def _csv(filas) -> bytes:
    return (CABECERA + "".join(f"{f};{d};{v};\n" for f, d, v in filas)).encode()


def _subir(p, contenido: bytes, perfil: str | None = None, cuenta="Cuenta Prueba", delimitador=";"):
    """Paso 1: cuenta, archivo y delimitador; con `perfil` salta a la previa."""
    p.goto(f"{p.base}/nueva/importar")
    p.get_by_label("Cuenta de destino").select_option(label=cuenta)
    p.get_by_label("Archivo CSV").set_input_files(files=[{"name": "extracto.csv", "mimeType": "text/csv", "buffer": contenido}])
    if delimitador:
        p.get_by_label("Delimitador").fill(delimitador)
    if perfil:
        p.get_by_label("Perfil CSV").select_option(label=perfil)
    p.get_by_role("button", name="Continuar").click()


def _perfil_por_asistente(p, nombre, modo="con_signo", columnas=None, transferencia=None):
    p.get_by_label("Nombre del perfil").fill(nombre)
    p.get_by_label("Columna de la fecha").select_option("Fecha")
    p.get_by_label("Columna de la descripción").select_option("Detalle")
    p.get_by_label("Cómo viene el importe").select_option(modo)
    for etiqueta, valor in (columnas or {"Columna del importe": "Valor"}).items():
        p.get_by_label(etiqueta).select_option(valor)
    if transferencia:
        p.get_by_label("Textos que marcan una transferencia").fill(transferencia)
    p.get_by_role("button", name="Guardar perfil y ver la previa").click()


def _conteos(p):
    return p.get_by_test_id("conteos")


def _tabla(p, nombre):
    return p.get_by_role("table", name=nombre)


def _confirmar(p):
    return p.get_by_role("button", name="Confirmar importación")


def _motivo(p):
    return p.get_by_test_id("motivo-confirmar")


def _resultado(p):
    return p.get_by_test_id("resultado")


def test_flujo_asistente_reimportar_y_solapar(pagina, api):
    """test_flujo: perfil y previa por el asistente, hostiles como texto, 409 al reimportar y solape."""
    p = pagina
    p.esperar(409, "POST", "/api/v1/importaciones")  # el archivo ya importado se rechaza
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    filas = [("01/03/2026", XSS1, "-45.000,00"), ("02/03/2026", "PAGO NOMINA EMPRESA SA", "3.000.000,00"),
             ("03/03/2026", "COMPRA CAFE CENTRAL", "-8.500,50"), ("04/03/2026", "PAGO TARJETA VISA", "-500.000,00"),
             ("10/03/2026", XSS2, "-2.000,00")]
    _subir(p, _csv(filas))
    expect(p.get_by_role("heading", name="2. Cree el perfil")).to_be_focused()
    _perfil_por_asistente(p, "Banco sintético", transferencia="PAGO TARJETA")
    expect(p.get_by_role("heading", name="3. Revise la previa")).to_be_visible()
    expect(_conteos(p)).to_contain_text("Filas leídas5")
    expect(_conteos(p)).to_contain_text("Nuevas5")
    # el HTML hostil se muestra como texto, nunca como elemento
    assert _tabla(p, "Filas de la previa").locator("img, script").count() == 0
    expect(_tabla(p, "Filas de la previa")).to_contain_text("<img src=x onerror=window.__xss_hit(1)>")
    _capturar(p, "importar-previa")
    _confirmar(p).click()
    expect(p.get_by_role("heading", name="4. Importación terminada")).to_be_focused()
    expect(_resultado(p)).to_contain_text("Se importaron 5 movimientos")
    _capturar(p, "importar-listo")

    # reimportar el mismo archivo: rechazado, sin duplicar
    _subir(p, _csv(filas), perfil=P1)
    expect(p.get_by_text("Este archivo ya se importó en esa cuenta")).to_be_visible()
    expect(p.get_by_label("Archivo CSV")).to_be_focused()

    # archivo solapado con una fila nueva: solo entra la nueva
    _subir(p, _csv(filas + [("12/03/2026", "COMPRA LIBRERIA", "-20.000,00")]), perfil=P1)
    expect(_conteos(p)).to_contain_text("Nuevas1")
    expect(_conteos(p)).to_contain_text("Duplicadas5")
    _confirmar(p).click()
    expect(_resultado(p)).to_contain_text("Se importó 1 movimiento")
    assert len(transacciones(api)) == 6
    assert p.vigilante.xss == []


def test_autodeteccion_unica_de_delimitador(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    _subir(p, _csv([("01/03/2026", "COMPRA UNO", "-1.000,00")]), delimitador=None)  # por defecto es «,»
    expect(_resultado_aviso(p)).to_contain_text("Se ajustaron la codificación y el delimitador")
    expect(p.get_by_role("heading", name="2. Cree el perfil")).to_be_visible()
    expect(p.get_by_role("option", name="Detalle")).to_have_count(4)  # fecha, descripción, referencia e importe ya tienen las columnas
    p.get_by_role("button", name="Volver").click()
    expect(p.get_by_label("Delimitador")).to_have_value(";")
    expect(p.get_by_role("heading", name="1. Elija la cuenta y el archivo CSV")).to_be_focused()


def _resultado_aviso(p):
    return p.get_by_role("region", name="Avisos")


def test_paso_uno_valida_y_sin_cuentas_pide_crear_una(pagina, api):
    p = pagina
    p.goto(f"{p.base}/nueva/importar")
    expect(p.get_by_text("Primero cree una cuenta")).to_be_visible()
    expect(p.get_by_role("link", name="Ir a cuentas")).to_be_visible()
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    p.reload()
    p.get_by_role("button", name="Continuar").click()
    expect(p.get_by_text("Elija la cuenta de destino.")).to_be_visible()
    expect(p.get_by_text("Elija un archivo CSV.")).to_be_visible()
    expect(p.get_by_label("Cuenta de destino")).to_be_focused()
    # los cuatro pasos y el actual
    pasos = p.get_by_role("list", name="Pasos de la importación")
    expect(pasos.locator("li")).to_have_count(4)
    expect(pasos.locator('li[aria-current="step"]')).to_have_text("1. Archivo")


def test_posibles_duplicados_importar_omitir_vincular(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    manual(api, cuenta, "2026-03-01", "-10000.00", "MANUAL A")
    manual(api, cuenta, "2026-03-01", "-20000.00", "MANUAL B")
    manual(api, cuenta, "2026-03-01", "-30000.00", "MANUAL C")
    _subir(p, csv_signo([("02/03/2026", "BANCO A", "-10.000,00", ""), ("02/03/2026", "BANCO B", "-20.000,00", ""),
                         ("02/03/2026", "BANCO C", "-30.000,00", ""), ("05/03/2026", "NUEVA", "-1.000,00", "")]), perfil=P1)
    expect(_conteos(p)).to_contain_text("Por decidir3")
    confirmar = _confirmar(p)
    expect(confirmar).to_be_disabled()
    expect(_motivo(p)).to_have_text("Falta decidir 3 posibles duplicados.")
    # cada dudosa muestra el movimiento existente con el que coincide
    fila_a = _tabla(p, "Posibles duplicados").locator("tbody tr", has_text="BANCO A")
    expect(fila_a).to_contain_text("MANUAL A")
    expect(fila_a).to_contain_text("10.000")
    expect(fila_a).to_contain_text("1 mar 2026")
    _capturar(p, "importar-dudosas")
    p.get_by_label("Decisión para la fila 1").select_option("importar")
    p.get_by_label("Decisión para la fila 2").select_option("omitir")
    expect(confirmar).to_be_disabled()
    expect(_motivo(p)).to_have_text("Falta decidir 1 posible duplicado.")
    p.get_by_label("Decisión para la fila 3").select_option("vincular")
    expect(confirmar).to_be_enabled()
    confirmar.click()
    expect(_resultado(p)).to_contain_text("Se importaron 2 movimientos. 2 filas no se importaron")
    descripciones = sorted(t["descripcion"] for t in transacciones(api))
    assert descripciones == ["BANCO A", "MANUAL A", "MANUAL B", "MANUAL C", "NUEVA"]


def test_mas_de_200_posibles_duplicadas_se_cargan_todas(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    n = 230
    filas = []
    for i in range(n):
        importe = -(1000 + i * 10)
        manual(api, cuenta, "2026-03-01", f"{importe}.00", f"MANUAL {i}")
        filas.append(("02/03/2026", f"BANCO {i}", f"{importe:,}".replace(",", ".") + ",00", ""))
    _subir(p, csv_signo(filas), perfil=P1)
    expect(_conteos(p)).to_contain_text(f"Por decidir{n}")
    expect(_tabla(p, "Posibles duplicados").locator("tbody tr")).to_have_count(n)
    expect(_motivo(p)).to_have_text(f"Falta decidir {n} posibles duplicados.")
    p.get_by_label(f"Decisión para la fila {n}").select_option("omitir")  # la última, de la 2.ª página
    expect(_motivo(p)).to_have_text(f"Falta decidir {n - 1} posibles duplicados.")
    p.get_by_role("button", name="Descartar").click()
    expect(p.get_by_text("La previa se descartó")).to_be_visible()


def test_filas_con_error_exigen_aceptacion(pagina, api):
    p = pagina
    sembrar_cuenta_y_perfil(api)
    _subir(p, csv_signo([("01/03/2026", "BUENA UNO", "-1.000,00", ""), ("99/99/2026", "FECHA MALA", "-2.000,00", ""),
                         ("03/03/2026", "IMPORTE MALO", "abc", ""), ("04/03/2026", "BUENA DOS", "-4.000,00", "")]), perfil=P1)
    expect(_conteos(p)).to_contain_text("Con error2")
    expect(_tabla(p, "Filas con error").locator("tbody tr")).to_have_count(2)
    expect(_tabla(p, "Filas con error")).to_contain_text("La fecha no coincide con el formato del perfil.")
    expect(_tabla(p, "Filas con error")).to_contain_text("El importe no se pudo leer.")
    confirmar = _confirmar(p)
    expect(confirmar).to_be_disabled()
    expect(_motivo(p)).to_contain_text("Marque que acepta omitir las filas con error")
    p.get_by_label("Acepto omitir las filas con error").check()
    expect(confirmar).to_be_enabled()
    confirmar.click()
    expect(_resultado(p)).to_contain_text("Se importaron 2 movimientos")
    assert sorted(t["descripcion"] for t in transacciones(api)) == ["BUENA DOS", "BUENA UNO"]


def test_descartar_previa_no_guarda_nada(pagina, api):
    p = pagina
    sembrar_cuenta_y_perfil(api)
    contenido = csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", "")])
    _subir(p, contenido, perfil=P1)
    expect(_conteos(p)).to_contain_text("Nuevas1")
    p.get_by_role("button", name="Descartar").click()
    expect(p.get_by_text("La previa se descartó")).to_be_visible()
    expect(p.get_by_role("heading", name="1. Elija la cuenta y el archivo CSV")).to_be_visible()
    assert transacciones(api) == []
    # una previa descartada no cuenta como importada: el mismo archivo vuelve a admitirse
    _subir(p, contenido, perfil=P1)
    expect(_conteos(p)).to_contain_text("Nuevas1")


def test_modos_debito_credito_e_indicador(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    deb = (b"Fecha;Detalle;Debito;Credito\n01/03/2026;COMPRA A;45.000,00;\n02/03/2026;NOMINA A;;3.000.000,00\n")
    _subir(p, deb)
    _perfil_por_asistente(p, "Débito y crédito", "debito_credito", {"Columna del débito": "Debito", "Columna del crédito": "Credito"})
    expect(_conteos(p)).to_contain_text("Nuevas2")
    _confirmar(p).click()
    expect(_resultado(p)).to_contain_text("Se importaron 2 movimientos")
    por = {t["descripcion"]: (t["importe"], t["tipo"]) for t in transacciones(api)}
    assert por == {"COMPRA A": ("-45000.00", "gasto"), "NOMINA A": ("3000000.00", "ingreso")}

    ind = (b"Fecha;Detalle;Valor;Tipo\n05/03/2026;COMPRA B;12.000,00;D\n06/03/2026;NOMINA B;500.000,00;C\n")
    _subir(p, ind)
    _perfil_por_asistente(p, "Con indicador", "importe_indicador", {"Columna del importe": "Valor", "Columna del indicador": "Tipo"})
    expect(_conteos(p)).to_contain_text("Nuevas2")
    _confirmar(p).click()
    expect(_resultado(p)).to_contain_text("Se importaron 2 movimientos")
    por = {t["descripcion"]: (t["importe"], t["tipo"]) for t in transacciones(api)}
    assert por["COMPRA B"] == ("-12000.00", "gasto") and por["NOMINA B"] == ("500000.00", "ingreso")


def test_perfil_exige_columnas_y_nombre(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    _subir(p, _csv([("01/03/2026", "COMPRA UNO", "-1.000,00")]))
    p.get_by_role("button", name="Guardar perfil y ver la previa").click()
    expect(p.get_by_text("Escriba un nombre para el perfil.")).to_be_visible()
    expect(p.get_by_text("Elija la columna de la fecha.")).to_be_visible()
    expect(p.get_by_text("Elija la columna del importe.")).to_be_visible()
    expect(p.get_by_label("Nombre del perfil")).to_be_focused()
    # los campos de cada modo solo existen en su modo
    p.get_by_label("Cómo viene el importe").select_option("debito_credito")
    expect(p.get_by_label("Columna del importe")).to_have_count(0)
    expect(p.get_by_label("Columna del débito")).to_be_visible()
    # nombre repetido: error junto al campo
    api.post("/perfiles-csv", json={"nombre": "Existente", "configuracion": PERFIL_SIGNO})
    p.esperar(409, "POST", "/api/v1/perfiles-csv")
    _perfil_por_asistente(p, "Existente")
    expect(p.get_by_text("Ya existe un perfil con ese nombre.")).to_be_visible()
    expect(p.get_by_label("Nombre del perfil")).to_be_focused()


def test_reintento_tras_fallo_reutiliza_el_perfil_y_versiona_si_cambia(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    fallos = {"n": 0}

    def fallar_dos_veces(ruta):
        if ruta.request.method == "POST" and fallos["n"] < 2:
            fallos["n"] += 1
            ruta.fulfill(status=500, content_type="application/problem+json",
                         body=json.dumps({"codigo": "error_interno", "title": "Error interno"}))
        else:
            ruta.continue_()

    p.route("**/api/v1/importaciones", fallar_dos_veces)
    p.esperar(500, "POST", "/api/v1/importaciones", 2)
    _subir(p, csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", "")]))
    p.get_by_label("Nombre del perfil").fill("Banco X")
    p.get_by_label("Columna de la fecha").select_option("Fecha")
    p.get_by_label("Columna de la descripción").select_option("Detalle")
    p.get_by_label("Columna del importe").select_option("Valor")
    enviar = p.get_by_role("button", name="Guardar perfil y ver la previa")
    enviar.click()
    expect(p.get_by_role("alert").filter(has_text="error interno")).to_be_visible()
    enviar.click()  # mismo perfil: se reutiliza, sin «Ya existe un perfil»
    expect(p.get_by_text("Ya existe un perfil con ese nombre.")).to_be_hidden()
    expect(p.get_by_role("alert").filter(has_text="error interno")).to_be_visible()
    assert [(x["nombre"], x["version"]) for x in api.get("/perfiles-csv").json()["items"]] == [("Banco X", 1)]
    # cambia la configuración antes del 3.er intento: nueva versión del mismo perfil
    p.get_by_label("Textos que marcan una transferencia").fill("PAGO TARJETA")
    enviar.click()
    expect(p.get_by_role("heading", name="3. Revise la previa")).to_be_visible()
    todos = api.get("/perfiles-csv", params={"solo_activos": "false"}).json()["items"]
    assert sorted((x["nombre"], x["version"], x["activo"]) for x in todos) == [("Banco X", 1, False), ("Banco X", 2, True)]
    # el selector del paso 1 muestra solo la versión activa
    p.get_by_role("button", name="Descartar").click()
    expect(p.get_by_role("option", name="Banco X (versión 2)")).to_have_count(1)
    expect(p.get_by_role("option", name="Banco X (versión 1)")).to_have_count(0)


def test_candidata_anulada_tras_la_previa_no_ofrece_vincular(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    mov = manual(api, cuenta, "2026-03-01", "-10000.00", "MANUAL A")

    def anular_antes_de_listar(ruta):
        api.delete(f"/transacciones/{mov['id']}")  # se anula después de crear la previa
        ruta.continue_()

    p.route("**/api/v1/importaciones/*/filas*", anular_antes_de_listar)
    _subir(p, csv_signo([("02/03/2026", "BANCO A", "-10.000,00", "")]), perfil=P1)
    fila = _tabla(p, "Posibles duplicados").locator("tbody tr", has_text="BANCO A")
    expect(fila).to_contain_text("fue anulado")
    opciones = p.get_by_label("Decisión para la fila 1").locator("option").all_inner_texts()
    assert "Vincular al movimiento existente" not in opciones
    assert {"Importar igualmente", "Omitir"} <= set(opciones)


def test_importacion_a_360_px(pagina, api):
    """test_movil: fecha, descripción e importe se ven en cada fila sin desplazar horizontalmente."""
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    manual(api, cuenta, "2026-03-01", "-1234567.89", LARGA)
    manual(api, cuenta, "2026-03-02", "-5000.00", "COMPRA DUDOSA MANUAL")
    _subir(p, csv_signo([("02/03/2026", "BANCO DUDOSA", "-5.000,00", ""), ("03/03/2026", LARGA, "-1.234.567,89", ""),
                         ("99/99/2026", "FILA CON ERROR", "-1,00", "")]), perfil=P1)
    expect(_conteos(p)).to_contain_text("Filas leídas3")
    expect(_tabla(p, "Posibles duplicados").locator("tbody tr").first.locator('td[data-label="Movimiento existente"]')).to_be_visible()
    for nombre in ("Filas de la previa", "Posibles duplicados"):
        tabla = _tabla(p, nombre)
        filas = tabla.locator("tbody tr")
        assert filas.count() > 0
        for i in range(filas.count()):
            for etiqueta in ("Fecha", "Descripción", "Importe"):
                celda = filas.nth(i).locator(f'td[data-label="{etiqueta}"]')
                expect(celda).to_be_visible()
                caja = celda.bounding_box()
                assert caja["x"] >= 0 and caja["x"] + caja["width"] <= 360, (nombre, i, etiqueta, caja)
        assert tabla.get_attribute("role") == "table"
        assert filas.first.get_attribute("role") == "row"
        assert tabla.locator("thead th").first.get_attribute("role") == "columnheader"
    expect(_tabla(p, "Filas con error").locator('td[data-label="Problema"]')).to_be_visible()
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    _capturar(p, "importar-previa-movil")


def test_ia_previa_exacta_solo_lo_marcado_sale(pagina_ia, api_ia, ia_falsa):
    """test_clasificacion: la previa muestra el texto saneado exacto, desmarcado, y la IA recibe solo lo marcado."""
    p = pagina_ia
    sembrar_cuenta_y_perfil(api_ia)
    ia_falsa.por_defecto = clasificador({
        "COMPRA CAFE CENTRAL": ("Alimentación", "alta"), "TIENDA DUDOSA": ("Ropa", "baja"),
        "COMPRA SUPERMERCADO NORTE": ("Alimentación", "media"),
    })
    contenido = csv_signo([
        ("01/03/2026", "COMPRA SUPERMERCADO NORTE 123456", "-45.000,00", ""),
        ("03/03/2026", "COMPRA CAFE CENTRAL ana@correo.com", "-8.500,50", ""),
        ("04/03/2026", "TIENDA DUDOSA 1234-5678", "-9.000,00", ""),
        ("05/03/2026", "COMPRA PRIVADA", "-1.000,00", ""),
        ("06/03/2026", "TRANSFERENCIA A PEDRO", "-2.000,00", "")])
    _subir(p, contenido, perfil=P1)
    expect(p.get_by_role("heading", name="Textos que se enviarían a la IA")).to_be_visible()
    tabla = _tabla(p, TABLA_IA)
    textos = tabla.locator("tbody td[data-label='Texto']").all_inner_texts()
    assert textos == ["COMPRA SUPERMERCADO NORTE", "COMPRA CAFE CENTRAL", "TIENDA DUDOSA", "COMPRA PRIVADA"]
    assert "ana@correo.com" not in p.get_by_role("region", name="Textos que se enviarían a la IA").inner_text()
    expect(p.get_by_test_id("ia-categorias")).to_contain_text("Alimentación (gasto)")
    expect(tabla.locator("input:checked")).to_have_count(0)  # desmarcadas por defecto
    expect(_confirmar(p)).to_be_visible()  # el botón indica que no envía nada
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    expect(p.get_by_role("button", name="Confirmar y enviar 4 textos a la IA")).to_be_visible()
    p.get_by_label("Enviar el texto de la fila 4").uncheck()
    expect(p.get_by_role("button", name="Confirmar y enviar 3 textos a la IA")).to_be_visible()
    expect(p.get_by_test_id("ia-resumen")).to_contain_text("3 textos marcados de 4")
    _capturar(p, "importar-previa-ia")
    p.get_by_role("button", name="Confirmar y enviar 3 textos a la IA").click()
    expect(_resultado(p)).to_be_visible()
    expect(p.get_by_test_id("resultado-clasificacion")).to_contain_text("La IA clasificó los textos enviados")
    enviados = [i["texto"] for s in ia_falsa.solicitudes for i in json.loads(s.usuario)["items"]]
    assert sorted(enviados) == ["COMPRA CAFE CENTRAL", "COMPRA SUPERMERCADO NORTE", "TIENDA DUDOSA"]
    por = {t["descripcion"]: t for t in transacciones(api_ia)}
    assert por["COMPRA CAFE CENTRAL ana@correo.com"]["origen_categoria"] == "ia"
    assert por["COMPRA PRIVADA"]["categoria_id"] is None  # excluida: no se envió
    assert por["TIENDA DUDOSA 1234-5678"]["categoria_sugerida_id"] is not None


def test_confirmar_sin_tocar_nada_no_envia_nada(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    sembrar_cuenta_y_perfil(api_ia)
    ia_falsa.por_defecto = clasificador({})
    _subir(p, csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", ""), ("02/03/2026", "COMPRA DOS", "-2.000,00", "")]), perfil=P1)
    expect(p.get_by_role("heading", name="Textos que se enviarían a la IA")).to_be_visible()
    expect(_tabla(p, TABLA_IA).locator("input:checked")).to_have_count(0)
    _confirmar(p).click()  # sin marcar nada
    expect(_resultado(p)).to_be_visible()
    expect(p.get_by_test_id("resultado-clasificacion")).to_contain_text("2 textos no se enviaron a la IA por no estar aprobados")
    assert ia_falsa.solicitudes == []
    assert len(transacciones(api_ia)) == 2


def test_ia_texto_hostil_se_muestra_como_texto_y_marcar_desmarcar(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    sembrar_cuenta_y_perfil(api_ia)
    ia_falsa.por_defecto = clasificador({})
    _subir(p, csv_signo([("01/03/2026", "<b>TIENDA</b> PELIGROSA", "-1.000,00", ""), ("02/03/2026", "COMPRA DOS", "-2.000,00", "")]), perfil=P1)
    tabla = _tabla(p, TABLA_IA)
    expect(tabla).to_contain_text("TIENDA</B> PELIGROSA")  # el servidor ya lo saneó; se ve como texto
    assert tabla.locator("b").count() == 0
    p.get_by_role("button", name="Marcar todos", exact=True).click()
    expect(tabla.locator("input:checked")).to_have_count(2)
    p.get_by_role("button", name="Desmarcar todos").click()
    expect(tabla.locator("input:checked")).to_have_count(0)
    expect(p.get_by_test_id("ia-resumen")).to_contain_text("Si no marca ninguno, no se envía nada a la IA.")
    assert p.vigilante.xss == [] and ia_falsa.solicitudes == []


def test_sin_estado_de_ia_no_se_ofrece_ni_se_envia_nada(pagina_ia, api_ia, ia_falsa):
    """Si falla /ia/consumo no hay lista de envío y la importación se confirma sin enviar nada."""
    p = pagina_ia
    sembrar_cuenta_y_perfil(api_ia)
    p.route("**/api/v1/ia/consumo*", lambda r: r.fulfill(
        status=500, content_type="application/problem+json", body=json.dumps({"codigo": "error_interno", "title": "Error"})))
    p.esperar(500, "GET", "/api/v1/ia/consumo", 1)
    _subir(p, csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", "")]), perfil=P1)
    expect(p.get_by_text("No se pudo comprobar el estado de la IA")).to_be_visible()
    expect(p.get_by_role("heading", name="Textos que se enviarían a la IA")).to_have_count(0)
    _confirmar(p).click()
    expect(_resultado(p)).to_be_visible()
    assert ia_falsa.solicitudes == []


def test_fallo_de_la_lista_de_envio_no_envia_nada(pagina_ia, api_ia, ia_falsa):
    p = pagina_ia
    sembrar_cuenta_y_perfil(api_ia)
    p.route("**/api/v1/clasificacion/categorias-envio", lambda r: r.fulfill(
        status=500, content_type="application/problem+json", body=json.dumps({"codigo": "error_interno", "title": "Error"})))
    p.esperar(500, "GET", "/api/v1/clasificacion/categorias-envio", 1)
    _subir(p, csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", "")]), perfil=P1)
    expect(p.get_by_text("No se pudieron preparar los textos para la IA")).to_be_visible()
    expect(p.get_by_role("button", name="Reintentar")).to_be_visible()
    _confirmar(p).click()
    expect(_resultado(p)).to_be_visible()
    assert ia_falsa.solicitudes == []


def test_doble_clic_en_confirmar_importa_una_vez(pagina, api):
    p = pagina
    sembrar_cuenta_y_perfil(api)
    _subir(p, csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", "")]), perfil=P1)
    expect(_conteos(p)).to_contain_text("Nuevas1")
    posts = []

    def retener(ruta):
        if ruta.request.method == "POST" and ruta.request.url.endswith("/confirmar"):
            posts.append(ruta)
        else:
            ruta.continue_()

    p.route("**/api/v1/importaciones/*/confirmar", retener)
    _confirmar(p).click()
    expect(_confirmar(p)).to_be_disabled()
    p.wait_for_timeout(300)
    assert len(posts) == 1
    posts[0].continue_()
    expect(_resultado(p)).to_contain_text("Se importó 1 movimiento")
    assert len(transacciones(api)) == 1
