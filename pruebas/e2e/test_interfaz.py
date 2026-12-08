"""La interfaz React en las URL de la aplicación: sin errores de consola, de red ni de CSP."""

from urllib.parse import urlsplit

import pytest

RUTAS = ["/", "/movimientos", "/presupuestos", "/importar", "/cuentas", "/categorias", "/reglas",
         "/clasificacion", "/ajustes"]


@pytest.mark.parametrize("ruta", RUTAS)
def test_carga_sin_errores_ni_violaciones_de_csp(compilado, pagina, ruta):
    origen = urlsplit(pagina.base).netloc
    ajenas: list[str] = []
    pagina.on("request", lambda r: ajenas.append(r.url) if urlsplit(r.url).netloc != origen else None)
    pagina.goto(pagina.base + ruta)
    pagina.wait_for_selector("#raiz > *", timeout=10_000)
    assert pagina.locator("h1").count() >= 1
    pagina.wait_for_timeout(500)  # deja pasar animaciones de entrada y cargas diferidas
    assert ajenas == []


def test_recarga_directa_y_ruta_desconocida(compilado, pagina):
    pagina.goto(pagina.base + "/reglas")
    pagina.wait_for_selector("#raiz > *")
    pagina.reload()
    pagina.wait_for_selector("#raiz > *")
    pagina.esperar(404, "GET", "/inexistente")
    r = pagina.goto(pagina.base + "/inexistente")
    assert r is not None and r.status == 404


@pytest.mark.parametrize("antigua,nueva", [("/nueva", "/"), ("/nueva/reglas", "/reglas"),
                                           ("/nueva/presupuestos?mes=2026-03", "/presupuestos?mes=2026-03")])
def test_marcadores_antiguos_de_nueva_llevan_a_la_ruta_sin_prefijo(compilado, pagina, antigua, nueva):
    pagina.goto(pagina.base + antigua)
    pagina.wait_for_selector("#raiz > *")
    assert pagina.url == pagina.base + nueva
    assert pagina.locator("h1").count() >= 1
