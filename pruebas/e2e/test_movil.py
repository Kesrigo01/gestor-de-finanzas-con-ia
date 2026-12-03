"""360 px: fecha, descripción e importe se ven en cada fila sin desplazar horizontalmente."""

from playwright.sync_api import expect

from pruebas.e2e.ayudas import csv_signo, manual, sembrar_cuenta_y_perfil, subir

LARGA = "COMPRA " + "DESCRIPCION MUY LARGA SIN ESPACIOS ".replace(" ", "_") * 3


def _dentro_del_viewport(p, tabla):
    """Cada fila: su fecha, descripción e importe están dentro de los 360 px de ancho."""
    filas = p.locator(f"{tabla} tbody tr")
    assert filas.count() > 0
    for i in range(filas.count()):
        for etiqueta in ("Fecha", "Descripción", "Importe"):
            celda = filas.nth(i).locator(f'td[data-label="{etiqueta}"]')
            expect(celda).to_be_visible()
            caja = celda.bounding_box()
            assert caja["x"] >= 0 and caja["x"] + caja["width"] <= 360, (tabla, i, etiqueta, caja)
    # ningún contenedor de tabla desplaza horizontalmente
    assert p.evaluate(f"""() => {{ const c = document.querySelector('{tabla}').closest('.tabla-sc');
                                    return c.scrollWidth <= c.clientWidth; }}""")
    assert p.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    # la semántica de tabla se conserva aunque se apile
    assert p.locator(tabla).get_attribute("role") == "table"
    assert filas.first.get_attribute("role") == "row"
    assert p.locator(f"{tabla} thead th").first.get_attribute("role") == "columnheader"


def test_importacion_y_movimientos_a_360_px(pagina, api):
    p = pagina
    p.set_viewport_size({"width": 360, "height": 740})
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    manual(api, cuenta, "2026-03-01", "-1234567.89", LARGA)
    manual(api, cuenta, "2026-03-02", "-5000.00", "COMPRA DUDOSA MANUAL")
    subir(p, csv_signo([("02/03/2026", "BANCO DUDOSA", "-5.000,00", ""), ("03/03/2026", LARGA, "-1.234.567,89", ""),
                        ("99/99/2026", "FILA CON ERROR", "-1,00", "")]), perfil="Banco sintético (versión 1)")
    expect(p.locator("#conteos")).to_contain_text("Filas leídas3")
    expect(p.locator("#tabla-dudosos tbody tr").first.locator('td[data-label="Movimiento existente"]')).to_be_visible()
    for tabla in ("#tabla-filas", "#tabla-dudosos"):
        _dentro_del_viewport(p, tabla)
    expect(p.locator('#tabla-errores td[data-label="Problema"]')).to_be_visible()
    p.goto(f"{p.base}/movimientos")
    expect(p.locator("#tabla tbody tr")).to_have_count(2)
    _dentro_del_viewport(p, "#tabla")
