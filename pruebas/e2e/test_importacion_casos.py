"""Casos del asistente de importación: dudosos, errores, descartar, modos de importe y reintentos."""

import json

from playwright.sync_api import expect

from pruebas.e2e.ayudas import csv_signo, manual, sembrar_cuenta_y_perfil, subir, transacciones

P1 = "Banco sintético (versión 1)"


def test_posibles_duplicados_importar_omitir_vincular(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    manual(api, cuenta, "2026-03-01", "-10000.00", "MANUAL A")
    manual(api, cuenta, "2026-03-01", "-20000.00", "MANUAL B")
    manual(api, cuenta, "2026-03-01", "-30000.00", "MANUAL C")
    subir(p, csv_signo([("02/03/2026", "BANCO A", "-10.000,00", ""), ("02/03/2026", "BANCO B", "-20.000,00", ""),
                        ("02/03/2026", "BANCO C", "-30.000,00", ""), ("05/03/2026", "NUEVA", "-1.000,00", "")]),
          perfil=P1)
    expect(p.locator("#conteos")).to_contain_text("Por decidir3")
    confirmar = p.get_by_role("button", name="Confirmar importación")
    expect(confirmar).to_be_disabled()
    expect(p.locator("#e-confirmar")).to_have_text("Falta decidir 3 posibles duplicados.")
    # cada dudosa muestra el movimiento existente con el que coincide
    fila_a = p.locator("#tabla-dudosos tbody tr", has_text="BANCO A")
    expect(fila_a).to_contain_text("MANUAL A")
    expect(fila_a).to_contain_text("10.000")
    expect(fila_a).to_contain_text("01 de mar de 2026")
    p.get_by_label("Decisión para la fila 1").select_option("importar")
    p.get_by_label("Decisión para la fila 2").select_option("omitir")
    expect(confirmar).to_be_disabled()
    expect(p.locator("#e-confirmar")).to_have_text("Falta decidir 1 posible duplicado.")
    p.get_by_label("Decisión para la fila 3").select_option("vincular")
    expect(confirmar).to_be_enabled()
    confirmar.click()
    expect(p.locator("#resultado")).to_contain_text("Se importaron 2 movimientos. 2 filas no se importaron")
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
    subir(p, csv_signo(filas), perfil=P1)
    expect(p.locator("#conteos")).to_contain_text(f"Por decidir{n}")
    expect(p.locator("#tabla-dudosos tbody tr")).to_have_count(n)
    expect(p.locator("#e-confirmar")).to_have_text(f"Falta decidir {n} posibles duplicados.")
    p.get_by_label(f"Decisión para la fila {n}").select_option("omitir")  # la última, de la 2.ª página
    expect(p.locator("#e-confirmar")).to_have_text(f"Falta decidir {n - 1} posibles duplicados.")
    p.get_by_role("button", name="Descartar").click()
    expect(p.get_by_text("La previa se descartó")).to_be_visible()


def test_filas_con_error_exigen_aceptacion(pagina, api):
    p = pagina
    sembrar_cuenta_y_perfil(api)
    subir(p, csv_signo([("01/03/2026", "BUENA UNO", "-1.000,00", ""), ("99/99/2026", "FECHA MALA", "-2.000,00", ""),
                        ("03/03/2026", "IMPORTE MALO", "abc", ""), ("04/03/2026", "BUENA DOS", "-4.000,00", "")]),
          perfil=P1)
    expect(p.locator("#conteos")).to_contain_text("Con error2")
    expect(p.locator("#tabla-errores tbody tr")).to_have_count(2)
    confirmar = p.get_by_role("button", name="Confirmar importación")
    expect(confirmar).to_be_disabled()
    expect(p.locator("#e-confirmar")).to_contain_text("Marque que acepta omitir las filas con error")
    p.get_by_label("Acepto omitir las filas con error").check()
    expect(confirmar).to_be_enabled()
    confirmar.click()
    expect(p.locator("#resultado")).to_contain_text("Se importaron 2 movimientos")
    assert sorted(t["descripcion"] for t in transacciones(api)) == ["BUENA DOS", "BUENA UNO"]


def test_descartar_previa_no_guarda_nada(pagina, api):
    p = pagina
    sembrar_cuenta_y_perfil(api)
    contenido = csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", "")])
    subir(p, contenido, perfil=P1)
    expect(p.locator("#conteos")).to_contain_text("Nuevas1")
    p.get_by_role("button", name="Descartar").click()
    expect(p.get_by_text("La previa se descartó")).to_be_visible()
    expect(p.get_by_role("heading", name="1. Elija la cuenta y el archivo CSV")).to_be_visible()
    assert transacciones(api) == []
    # una previa descartada no cuenta como importada: el mismo archivo vuelve a admitirse
    subir(p, contenido, perfil=P1)
    expect(p.locator("#conteos")).to_contain_text("Nuevas1")


def _perfil_por_asistente(p, nombre, modo, columnas):
    p.get_by_label("Nombre del perfil").fill(nombre)
    p.get_by_label("Columna de la fecha").select_option("Fecha")
    p.get_by_label("Columna de la descripción").select_option("Detalle")
    p.get_by_label("Cómo viene el importe").select_option(modo)
    for selector, valor in columnas.items():
        p.locator(selector).select_option(valor)
    p.get_by_role("button", name="Guardar perfil y ver la previa").click()


def test_modos_debito_credito_e_indicador(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    deb = (b"Fecha;Detalle;Debito;Credito\n01/03/2026;COMPRA A;45.000,00;\n"
           b"02/03/2026;NOMINA A;;3.000.000,00\n")
    subir(p, deb)
    _perfil_por_asistente(p, "Débito y crédito", "debito_credito", {"#p-deb": "Debito", "#p-cre": "Credito"})
    expect(p.locator("#conteos")).to_contain_text("Nuevas2")
    p.get_by_role("button", name="Confirmar importación").click()
    expect(p.locator("#resultado")).to_contain_text("Se importaron 2 movimientos")
    por = {t["descripcion"]: (t["importe"], t["tipo"]) for t in transacciones(api)}
    assert por == {"COMPRA A": ("-45000.00", "gasto"), "NOMINA A": ("3000000.00", "ingreso")}

    ind = (b"Fecha;Detalle;Valor;Tipo\n05/03/2026;COMPRA B;12.000,00;D\n"
           b"06/03/2026;NOMINA B;500.000,00;C\n")
    subir(p, ind)
    _perfil_por_asistente(p, "Con indicador", "importe_indicador", {"#p-imp2": "Valor", "#p-ind": "Tipo"})
    expect(p.locator("#conteos")).to_contain_text("Nuevas2")
    p.get_by_role("button", name="Confirmar importación").click()
    expect(p.locator("#resultado")).to_contain_text("Se importaron 2 movimientos")
    por = {t["descripcion"]: (t["importe"], t["tipo"]) for t in transacciones(api)}
    assert por["COMPRA B"] == ("-12000.00", "gasto") and por["NOMINA B"] == ("500000.00", "ingreso")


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
    subir(p, csv_signo([("01/03/2026", "COMPRA UNO", "-1.000,00", "")]))
    p.get_by_label("Nombre del perfil").fill("Banco X")
    p.get_by_label("Columna de la fecha").select_option("Fecha")
    p.get_by_label("Columna de la descripción").select_option("Detalle")
    p.locator("#p-valor").select_option("Valor")
    enviar = p.get_by_role("button", name="Guardar perfil y ver la previa")
    enviar.click()
    expect(p.locator("#e-p-general")).to_contain_text("error interno")
    enviar.click()  # mismo perfil: se reutiliza, sin «Ya existe un perfil»
    expect(p.get_by_text("Ya existe un perfil con ese nombre.")).to_be_hidden()
    expect(p.locator("#e-p-general")).to_contain_text("error interno")
    assert [(x["nombre"], x["version"]) for x in api.get("/perfiles-csv").json()["items"]] == [("Banco X", 1)]
    # cambia la configuración antes del 3.er intento: nueva versión del mismo perfil
    p.get_by_label("Textos que marcan una transferencia").fill("PAGO TARJETA")
    enviar.click()
    expect(p.get_by_role("heading", name="3. Revise la previa")).to_be_visible()
    todos = api.get("/perfiles-csv", params={"solo_activos": "false"}).json()["items"]
    assert sorted((x["nombre"], x["version"], x["activo"]) for x in todos) == [
        ("Banco X", 1, False), ("Banco X", 2, True)]
    # el selector del paso 1 muestra solo la versión activa
    p.get_by_role("button", name="Descartar").click()
    opciones = p.locator("#i-perfil option").all_inner_texts()
    assert "Banco X (versión 2)" in opciones and "Banco X (versión 1)" not in opciones


def test_candidata_anulada_tras_la_previa_no_ofrece_vincular(pagina, api):
    p = pagina
    cuenta, _ = sembrar_cuenta_y_perfil(api)
    mov = manual(api, cuenta, "2026-03-01", "-10000.00", "MANUAL A")

    def anular_antes_de_listar(ruta):
        api.delete(f"/transacciones/{mov['id']}")  # se anula después de crear la previa
        ruta.continue_()

    p.route("**/api/v1/importaciones/*/filas*", anular_antes_de_listar)
    subir(p, csv_signo([("02/03/2026", "BANCO A", "-10.000,00", "")]), perfil=P1)
    fila = p.locator("#tabla-dudosos tbody tr", has_text="BANCO A")
    expect(fila).to_contain_text("fue anulado")
    opciones = p.get_by_label("Decisión para la fila 1").locator("option").all_inner_texts()
    assert "Vincular al movimiento existente" not in opciones
    assert {"Importar igualmente", "Omitir"} <= set(opciones)
