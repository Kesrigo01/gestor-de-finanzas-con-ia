"""Páginas HTML (Jinja2) y archivos estáticos. Los datos llegan después por la API JSON."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape

RAIZ = Path(__file__).resolve().parent
ESTATICOS = RAIZ / "estaticos"
entorno = Environment(
    loader=FileSystemLoader(RAIZ / "plantillas"), autoescape=select_autoescape(default=True),
    auto_reload=False,
)

PAGINAS = {
    "/": ("dashboard", "Resumen del mes"),
    "/movimientos": ("movimientos", "Movimientos"),
    "/cuentas": ("cuentas", "Cuentas"),
    "/categorias": ("categorias", "Categorías"),
    "/reglas": ("reglas", "Reglas"),
    "/clasificacion": ("clasificacion", "Clasificación"),
    "/privacidad": ("privacidad", "Privacidad"),
    "/presupuestos": ("presupuestos", "Presupuestos"),
    "/importar": ("importar", "Importar movimientos"),
}
NAVEGACION = [(r, t) for r, (_, t) in PAGINAS.items()]

router = APIRouter(include_in_schema=False)


def _pagina(ruta: str, clave: str, titulo: str):
    plantilla = entorno.get_template(f"{clave}.html")

    @router.get(ruta, response_class=HTMLResponse, name=f"pagina_{clave}")
    def pagina(request: Request):
        return HTMLResponse(
            plantilla.render(clave=clave, titulo=titulo, ruta=ruta, navegacion=NAVEGACION)
        )


for _ruta, (_clave, _titulo) in PAGINAS.items():
    _pagina(_ruta, _clave, _titulo)

estaticos = StaticFiles(directory=ESTATICOS)
