"""La interfaz React bajo /nueva: sin errores de consola, de red ni de CSP; `/` intacta."""

from urllib.parse import urlsplit

import pytest

RUTAS = ["/nueva", "/nueva/movimientos", "/nueva/presupuestos", "/nueva/importar",
         "/nueva/cuentas", "/nueva/categorias", "/nueva/reglas", "/nueva/clasificacion",
         "/nueva/ajustes"]


@pytest.mark.parametrize("ruta", RUTAS)
def test_nueva_carga_sin_errores_ni_violaciones_de_csp(compilado, pagina, ruta):
    origen = urlsplit(pagina.base).netloc
    ajenas: list[str] = []
    pagina.on("request", lambda r: ajenas.append(r.url) if urlsplit(r.url).netloc != origen else None)
    pagina.goto(pagina.base + ruta)
    pagina.wait_for_selector("#raiz > *", timeout=10_000)
    assert pagina.locator("h1").count() >= 1
    pagina.wait_for_timeout(500)  # deja pasar animaciones de entrada y cargas diferidas
    assert ajenas == []


def test_nueva_recarga_directa_y_ruta_desconocida(compilado, pagina):
    pagina.goto(pagina.base + "/nueva/reglas")
    pagina.wait_for_selector("#raiz > *")
    pagina.reload()
    pagina.wait_for_selector("#raiz > *")
    pagina.esperar(404, "GET", "/nueva/inexistente")
    r = pagina.goto(pagina.base + "/nueva/inexistente")
    assert r is not None and r.status == 404


def test_interfaz_actual_sigue_igual(compilado, pagina):
    pagina.goto(pagina.base + "/")
    assert pagina.locator("h1").inner_text() == "Resumen del mes"
    pagina.wait_for_load_state("networkidle")
