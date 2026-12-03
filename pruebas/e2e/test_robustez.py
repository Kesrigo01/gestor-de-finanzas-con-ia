"""Robustez de la interfaz, comprobaciones del vigilante y de los estáticos."""

import http.client
import json
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from pruebas.e2e.ayudas import manual, transacciones
from pruebas.e2e.conftest import nueva_pagina


def test_error_del_servidor_muestra_salida_y_reintenta(pagina):
    p = pagina
    p.route("**/api/v1/dashboard**", lambda r: r.fulfill(
        status=500, content_type="application/problem+json",
        body=json.dumps({"codigo": "error_interno", "title": "Error interno"})))
    p.esperar(500, "GET", "/api/v1/dashboard", 1)
    p.goto(f"{p.base}/?mes=2026-03")
    expect(p.get_by_role("heading", name="No se pudo cargar")).to_be_visible()
    expect(p.locator("#estado").get_by_role("alert")).to_contain_text("error interno")
    p.unroute("**/api/v1/dashboard**")
    p.get_by_role("button", name="Reintentar").click()
    expect(p.locator("#cifras .cifra")).to_have_count(3)


def test_mes_invalido_se_valida_sin_llamar_a_la_api(pagina):
    p = pagina
    p.goto(f"{p.base}/?mes=9999-12")  # fuera de rango: vuelve al mes en curso, sin 422
    expect(p.locator("#cifras .cifra")).to_have_count(3)
    p.evaluate("""() => { const i = document.getElementById('mes'); i.type = 'text';
                           i.value = '2026-13'; i.dispatchEvent(new Event('change')); }""")
    alerta = p.locator("#e-mes")
    expect(alerta).to_contain_text("formato AAAA-MM")
    assert alerta.get_attribute("role") == "alert"
    expect(p.get_by_text("Formato AAAA-MM, por ejemplo 2026-03.")).to_be_visible()
    # el cambio de mes se anuncia a lectores de pantalla
    p.evaluate("""() => { const i = document.getElementById('mes'); i.type = 'month';
                           i.value = '2026-02'; i.dispatchEvent(new Event('change')); }""")
    expect(p.locator("#anuncio")).to_have_text("Mostrando febrero de 2026.")


def test_anular_el_unico_de_la_ultima_pagina_retrocede(pagina, api):
    p = pagina
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    for i in range(26):
        manual(api, cuenta, f"2026-03-{i + 1:02d}", f"-{1000 + i}.00", f"MOV {i:02d}")
    p.goto(f"{p.base}/movimientos")
    expect(p.locator("#tabla tbody tr")).to_have_count(25)
    p.get_by_role("button", name="Siguiente").click()
    expect(p.locator("#tabla tbody tr")).to_have_count(1)
    expect(p.locator("#pagina-n")).to_have_text("Página 2")
    p.get_by_role("button", name="Anular «MOV 00»").click()
    p.get_by_role("button", name="Anular", exact=True).click()
    expect(p.locator("#pagina-n")).to_have_text("Página 1")
    expect(p.locator("#tabla tbody tr")).to_have_count(25)
    expect(p.locator('#tabla [data-accion="editar"]').first).to_be_focused()
    assert len(transacciones(api)) == 25


def test_activar_y_renombrar_devuelven_el_foco(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    p.goto(f"{p.base}/cuentas")
    p.get_by_role("button", name="Desactivar la cuenta «Cuenta Prueba»").click()
    expect(p.get_by_role("button", name="Activar la cuenta «Cuenta Prueba»")).to_be_focused()
    p.get_by_role("button", name="Renombrar la cuenta «Cuenta Prueba»").click()
    p.get_by_label("Nombre", exact=True).fill("Cuenta Nueva")
    p.get_by_role("button", name="Guardar").click()
    expect(p.get_by_role("button", name="Renombrar la cuenta «Cuenta Nueva»")).to_be_focused()


def test_errores_de_aviso_son_alertas_persistentes(pagina, api):
    p = pagina
    api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"})
    p.route("**/api/v1/cuentas/*", lambda r: r.fulfill(
        status=500, content_type="application/problem+json",
        body=json.dumps({"codigo": "error_interno", "title": "Error interno"})) if r.request.method == "PATCH" else r.continue_())
    cuenta_id = api.get("/cuentas").json()["items"][0]["id"]
    p.esperar(500, "PATCH", f"/api/v1/cuentas/{cuenta_id}", 1)
    p.goto(f"{p.base}/cuentas")
    p.get_by_role("button", name="Desactivar la cuenta «Cuenta Prueba»").click()
    alerta = p.locator("#avisos [role=alert]")
    expect(alerta).to_contain_text("error interno")
    p.wait_for_timeout(7000)  # no desaparece solo
    expect(alerta).to_be_visible()
    alerta.get_by_role("button", name="Cerrar el aviso de error").click()
    expect(alerta).to_have_count(0)


def test_presupuestos_incluye_categorias_desactivadas_con_presupuesto(pagina, api):
    p = pagina
    cats = {c["nombre"]: c for c in api.get("/categorias", params={"limite": 200}).json()["items"]}
    api.put(f"/presupuestos/{cats['Ropa']['id']}/2026-03", json={"importe": "55000.00"})
    api.patch(f"/categorias/{cats['Ropa']['id']}", json={"activa": False})
    api.patch(f"/categorias/{cats['Educación']['id']}", json={"activa": False})
    p.goto(f"{p.base}/presupuestos?mes=2026-03")
    expect(p.get_by_role("rowheader", name="Ropa (desactivada)")).to_be_visible()
    expect(p.get_by_label("Presupuesto de Ropa para marzo de 2026")).to_have_value("55000.00")
    expect(p.get_by_role("rowheader", name="Educación")).to_have_count(0)  # inactiva y sin presupuesto
    p.get_by_label("Presupuesto de Ropa para marzo de 2026").fill("60000")
    guardar = p.get_by_role("button", name="Guardar presupuesto de Ropa")
    guardar.click()
    expect(p.get_by_text("Presupuesto de Ropa guardado.")).to_be_visible()
    expect(guardar).to_be_focused()


# ---- el vigilante falla ante casos inyectados

@pytest.fixture
def libre(navegador, servidor_web):
    p = nueva_pagina(navegador)
    p.goto(f"{servidor_web}/cuentas")
    yield p
    p.context.close()


def test_vigilante_acepta_solo_lo_declarado(libre):
    p = libre
    p.vigilante.esperar(404, "GET", "/api/v1/no-existe", 1)
    p.evaluate("fetch('/api/v1/no-existe')")
    p.wait_for_timeout(400)
    p.vigilante.verificar()


@pytest.mark.parametrize("caso", ["http_inesperado", "esperado_ausente", "cantidad_distinta", "consola",
                                  "csp_tras_navegar", "pageerror"])
def test_vigilante_falla_ante_casos_inyectados(libre, caso):
    p, v = libre, libre.vigilante
    if caso == "http_inesperado":
        p.evaluate("fetch('/api/v1/no-existe')")
    elif caso == "esperado_ausente":
        v.esperar(409, "POST", "/api/v1/importaciones", 1)
    elif caso == "cantidad_distinta":
        v.esperar(404, "GET", "/api/v1/no-existe", 1)
        p.evaluate("Promise.all([fetch('/api/v1/no-existe'), fetch('/api/v1/no-existe')])")
    elif caso == "consola":
        p.evaluate("console.error('boom')")
    elif caso == "pageerror":
        p.evaluate("setTimeout(() => { throw new Error('boom') }, 0)")
    else:  # un script en línea viola la CSP; el registro debe sobrevivir a la navegación siguiente
        p.evaluate("""() => { const s = document.createElement('script');
                              s.textContent = 'window.__x = 1'; document.head.append(s); }""")
        p.wait_for_timeout(300)
        p.goto(f"{p.url.rsplit('/', 1)[0]}/categorias")
    p.wait_for_timeout(400)
    with pytest.raises(AssertionError):
        v.verificar()


def test_registro_de_xss_sobrevive_a_la_navegacion(libre):
    p = libre
    p.evaluate("window.__xss_hit(9)")
    p.goto(f"{p.url.rsplit('/', 1)[0]}/categorias")
    p.wait_for_timeout(200)
    assert p.vigilante.xss == ["9"]
    p.vigilante.xss.clear()


# ---- estáticos con ruta cruda (sin normalizar por el cliente)

@pytest.mark.parametrize("ruta", [
    "/static/../app/config.py", "/static/%2e%2e/app/config.py", "/static/..%2fapp%2fconfig.py",
    "/static/js/../../config.py", "/static//etc/passwd", "/static/..%5capp%5cconfig.py",
])
def test_estaticos_rechazan_path_traversal_crudo(servidor_web, ruta):
    partes = urlsplit(servidor_web)
    conexion = http.client.HTTPConnection("127.0.0.1", partes.port, timeout=5)
    conexion.request("GET", ruta, headers={"Host": "localhost"})
    r = conexion.getresponse()
    cuerpo = r.read().decode(errors="replace")
    conexion.close()
    assert r.status in (400, 404), (ruta, r.status)
    assert "database_url" not in cuerpo and "class Config" not in cuerpo and "root:" not in cuerpo


def test_carrera_en_movimientos_gana_la_ultima_respuesta(pagina, api):
    """La respuesta lenta de un filtro anterior no pisa a la del filtro más reciente."""
    p = pagina
    cuenta = api.post("/cuentas", json={"nombre": "Cuenta Prueba", "tipo": "ahorros"}).json()
    for nombre in ("ALFA", "BETA"):
        manual(api, cuenta, "2026-03-01", "-1000.00", f"MOV {nombre}")
    p.goto(f"{p.base}/movimientos")
    expect(p.locator("#tabla tbody tr")).to_have_count(2)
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
    expect(p.locator("#tabla tbody tr")).to_have_count(1)
    expect(p.locator("#tabla")).to_contain_text("MOV BETA")
    retenidas[0].continue_()  # ahora llega, tarde, la respuesta de ALFA
    p.wait_for_timeout(800)
    expect(p.locator("#tabla")).to_contain_text("MOV BETA")
    expect(p.locator("#tabla")).not_to_contain_text("MOV ALFA")
    expect(p.locator("#estado")).to_be_hidden()


def test_vigilante_conserva_la_violacion_de_csp_aunque_no_haya_consola(libre):
    """El registro de CSP es independiente del error de consola y sobrevive a la navegación."""
    p, v = libre, libre.vigilante
    p.evaluate("""() => { const s = document.createElement('script');
                          s.textContent = 'window.__x = 1'; document.head.append(s); }""")
    p.wait_for_timeout(300)
    v.problemas.clear()  # se descarta lo que vio la consola: solo queda el registro de CSP
    p.goto(f"{p.url.rsplit('/', 1)[0]}/categorias")
    p.wait_for_timeout(300)
    assert v.problemas == [] and v.csp, v.csp
    with pytest.raises(AssertionError, match="violación de CSP"):
        v.verificar()
