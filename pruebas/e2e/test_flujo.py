"""Flujo completo: cuenta, perfil CSV, importación, reimportación sin duplicar, categoría y dashboard."""

import os
import re
from pathlib import Path

from playwright.sync_api import expect

from pruebas.datos.csvs import CABECERA

CAPTURAS = os.environ.get("CAPTURAS_DIR")
XSS1 = "<img src=x onerror=window.__xss_hit(1)>COMPRA SUPERMERCADO"
XSS2 = "<script>window.__xss_hit(2)</script> TIENDA"
FILAS = [
    ("01/03/2026", XSS1, "-45.000,00"),
    ("02/03/2026", "PAGO NOMINA EMPRESA SA", "3.000.000,00"),
    ("03/03/2026", "COMPRA CAFE CENTRAL", "-8.500,50"),
    ("04/03/2026", "PAGO TARJETA VISA", "-500.000,00"),
    ("10/03/2026", XSS2, "-2.000,00"),
]


def _csv(filas) -> bytes:
    return (CABECERA + "".join(f"{f};{d};{v};\n" for f, d, v in filas)).encode()


def _solo_cifra(texto: str) -> str:
    return re.sub(r"[^\d,.\-]", "", texto)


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


def _importar(p, contenido: bytes, perfil=None):
    p.goto(f"{p.base}/importar")
    p.get_by_label("Cuenta de destino").select_option(label="Cuenta Prueba")
    p.locator("#i-archivo").set_input_files(
        files=[{"name": "extracto.csv", "mimeType": "text/csv", "buffer": contenido}])
    p.locator("#i-delim").fill(";")
    if perfil:
        p.get_by_label("Perfil CSV").select_option(label=perfil)
    p.get_by_role("button", name="Continuar").click()


def test_flujo_completo(pagina):
    p = pagina
    p.esperar(409, "POST", "/api/v1/importaciones")  # el archivo ya importado se rechaza

    # Teclado: el primer foco es el enlace para saltar al contenido, visible.
    p.goto(f"{p.base}/cuentas")
    p.keyboard.press("Tab")
    expect(p.get_by_text("Saltar al contenido")).to_be_focused()

    # Estado vacío y alta de cuenta
    expect(p.get_by_role("heading", name="Todavía no hay cuentas")).to_be_visible()
    p.get_by_label("Nombre de la cuenta").fill("Cuenta Prueba")
    p.get_by_role("button", name="Crear cuenta").click()
    expect(p.get_by_role("cell", name="Ahorros")).to_be_visible()
    # Validación junto al campo
    p.get_by_role("button", name="Crear cuenta").click()
    expect(p.get_by_text("Escriba un nombre.")).to_be_visible()

    # Asistente: perfil + previa
    _importar(p, _csv(FILAS))
    p.get_by_label("Nombre del perfil").fill("Banco sintético")
    p.get_by_label("Columna de la fecha").select_option("Fecha")
    p.get_by_label("Columna de la descripción").select_option("Detalle")
    p.locator("#p-valor").select_option("Valor")
    p.get_by_label("Textos que marcan una transferencia").fill("PAGO TARJETA")
    p.get_by_role("button", name="Guardar perfil y ver la previa").click()
    expect(p.get_by_role("heading", name="3. Revise la previa")).to_be_visible()
    conteos = p.locator("#conteos")
    expect(conteos).to_contain_text("Filas leídas5")
    expect(conteos).to_contain_text("Nuevas5")
    # el HTML hostil se muestra como texto, nunca como elemento
    assert p.locator("#tabla-filas img, #tabla-filas script").count() == 0
    expect(p.locator("#tabla-filas")).to_contain_text("<img src=x onerror=window.__xss_hit(1)>")
    _capturar(p, "importacion-previa")
    p.get_by_role("button", name="Confirmar importación").click()
    expect(p.locator("#resultado")).to_contain_text("Se importaron 5 movimientos")

    # Reimportar el mismo archivo: rechazado, sin duplicar
    _importar(p, _csv(FILAS), perfil="Banco sintético (versión 1)")
    expect(p.get_by_text("Este archivo ya se importó en esa cuenta")).to_be_visible()

    # Archivo solapado con una fila nueva: solo entra la nueva
    _importar(p, _csv(FILAS + [("12/03/2026", "COMPRA LIBRERIA", "-20.000,00")]),
              perfil="Banco sintético (versión 1)")
    expect(p.locator("#conteos")).to_contain_text("Nuevas1")
    expect(p.locator("#conteos")).to_contain_text("Duplicadas5")
    p.get_by_role("button", name="Confirmar importación").click()
    expect(p.locator("#resultado")).to_contain_text("Se importó 1 movimiento")

    # Movimientos: 6 en total, hostiles como texto, cambiar categoría
    p.goto(f"{p.base}/movimientos")
    expect(p.locator("#tabla tbody tr")).to_have_count(6)
    assert p.locator("#tabla img, #tabla script").count() == 0
    expect(p.locator("#tabla")).to_contain_text(XSS2)
    sel = p.get_by_label("Categoría de «COMPRA CAFE CENTRAL»")
    sel.select_option(label="Alimentación")
    expect(p.get_by_text("Categoría actualizada.")).to_be_visible()
    p.reload()
    expect(p.get_by_label("Categoría de «COMPRA CAFE CENTRAL»")).to_have_value(
        p.get_by_label("Categoría de «COMPRA CAFE CENTRAL»").locator("option", has_text="Alimentación").get_attribute("value"))
    # Filtro por texto y sin categoría
    p.get_by_label("Texto en la descripción").fill("cafe")
    p.get_by_role("button", name="Filtrar").click()
    expect(p.locator("#tabla tbody tr")).to_have_count(1)
    p.get_by_role("button", name="Limpiar").click()
    expect(p.locator("#tabla tbody tr")).to_have_count(6)

    # Presupuesto de Alimentación
    p.goto(f"{p.base}/presupuestos?mes=2026-03")
    p.get_by_label("Presupuesto de Alimentación para marzo de 2026").fill("10000")
    p.get_by_role("button", name="Guardar presupuesto de Alimentación").click()
    expect(p.get_by_text("Presupuesto de Alimentación guardado.")).to_be_visible()

    # Dashboard: cifras SQL (abril sin datos del mes anterior no aplica: marzo)
    p.goto(f"{p.base}/?mes=2026-03")
    cifras = p.locator("#cifras .cifra")
    expect(cifras).to_have_count(3)
    # ingreso 3.000.000; gasto 45.000 + 8.500,50 + 2.000 + 20.000 = 75.500,50; transferencia excluida
    assert _solo_cifra(cifras.nth(0).locator(".valor").inner_text()) == "3.000.000"
    assert _solo_cifra(cifras.nth(1).locator(".valor").inner_text()) == "75.500,50"
    assert _solo_cifra(cifras.nth(2).locator(".valor").inner_text()) == "2.924.499,50"
    expect(cifras.nth(1)).to_contain_text("Sin movimientos en febrero de 2026")
    expect(p.locator("#presupuestos")).to_contain_text("Alimentación")
    expect(p.locator("#presupuestos")).to_contain_text("8.500,50")
    expect(p.locator("#presupuestos progress")).to_have_count(1)
    for texto in ("Sin datos: el resumen", "Sin datos: los consejos", "Sin datos: la previsión"):
        expect(p.get_by_text(texto)).to_be_visible()
    # gráficos dibujados y alternativa en tabla
    for canvas in ("g-categorias", "g-presupuestos", "g-evolucion", "g-rvp"):
        assert p.evaluate(f"Boolean(window.Chart.getChart('{canvas}'))"), canvas
    p.get_by_text("Ver como tabla").first.click()
    expect(p.locator("#t-categorias")).to_contain_text("Sin categoría")
    expect(p.locator("#t-categorias")).to_contain_text("8.500,50")
    _capturar(p, "dashboard")

    # Alta, edición y anulación manual cambian las cifras
    p.goto(f"{p.base}/movimientos")
    d = p.locator("#dlg-mov")
    p.get_by_role("button", name="Agregar movimiento").click()
    d.get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Elija una cuenta.")).to_be_visible()
    expect(p.get_by_text("Escriba una descripción.")).to_be_visible()
    d.get_by_label("Cuenta", exact=True).select_option(label="Cuenta Prueba")
    d.get_by_label("Fecha").fill("2026-03-15")
    d.get_by_label("Importe (COP)").fill("-12.000,00")
    d.get_by_label("Descripción").fill("Taxi")
    d.get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Use solo números, punto decimal")).to_be_visible()
    d.get_by_label("Importe (COP)").fill("-12000.00")
    d.get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Movimiento agregado.")).to_be_visible()
    expect(p.locator("#nuevo")).to_be_focused()
    expect(p.locator("#tabla tbody tr")).to_have_count(7)
    p.get_by_role("button", name="Editar «Taxi»").click()
    d.get_by_label("Importe (COP)").fill("-13000.00")
    d.get_by_role("button", name="Guardar").click()
    expect(p.get_by_text("Movimiento actualizado.")).to_be_visible()
    p.get_by_role("button", name="Anular «Taxi»").click()
    p.get_by_role("button", name="Anular", exact=True).click()
    expect(p.get_by_text("Movimiento anulado.")).to_be_visible()
    expect(p.locator('#tabla [data-accion="editar"]').first).to_be_focused()
    p.get_by_label("Categoría de «COMPRA CAFE CENTRAL»").wait_for()
    _capturar(p, "movimientos")
    p.goto(f"{p.base}/?mes=2026-03")
    expect(p.locator("#cifras .cifra").nth(1).locator(".valor")).to_be_visible()
    assert _solo_cifra(p.locator("#cifras .cifra").nth(1).locator(".valor").inner_text()) == "75.500,50"

    # Mes siguiente sin datos: estado vacío; comparación con marzo
    p.goto(f"{p.base}/?mes=2026-04")
    expect(p.get_by_role("heading", name="Sin movimientos en abril de 2026")).to_be_visible()

    # Categorías y responsive a 360 px en todas las pantallas
    p.goto(f"{p.base}/categorias")
    expect(p.get_by_role("cell", name="Gasto").first).to_be_visible()
    for ruta in ("/", "/?mes=2026-03", "/movimientos", "/cuentas", "/categorias",
                 "/presupuestos?mes=2026-03", "/importar"):
        p.goto(f"{p.base}{ruta}")
        p.wait_for_load_state("networkidle")
        _sin_desborde(p)
    assert p.vigilante.xss == []  # ningún HTML hostil se ejecutó, tampoco tras navegar
