"""Páginas HTML (Jinja2) y archivos estáticos. Los datos llegan después por la API JSON."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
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


# --- Interfaz React (ADR 0002): compilado estático de interfaz/, en convivencia bajo /nueva ---------
# Local: <repo>/interfaz/dist. Contenedor: /srv/interfaz/dist (misma ruta relativa a `app/`).
DIST = RAIZ.parents[1] / "interfaz" / "dist"
# Lista explícita, sin comodín: cualquier otra ruta sigue en 404 y `/api` nunca devuelve HTML.
RUTAS_INTERFAZ = (
    "/nueva", "/nueva/movimientos", "/nueva/presupuestos", "/nueva/importar", "/nueva/cuentas",
    "/nueva/categorias", "/nueva/reglas", "/nueva/clasificacion", "/nueva/ajustes",
)
MENSAJE_SIN_COMPILADO = (
    "La interfaz nueva no está compilada: falta interfaz/dist/index.html. "
    "Ejecute `npm ci && npm run build` en interfaz/ (o reconstruya la imagen Docker). "
    "La interfaz actual sigue disponible en /."
)


def interfaz_disponible() -> bool:
    return (DIST / "index.html").is_file()


def _servir_index():
    # Se lee en cada petición (archivo pequeño): una reconstrucción se ve sin reiniciar y el
    # HTML nunca queda en caché, porque referencia archivos con hash que sí cambian de nombre.
    try:
        html = (DIST / "index.html").read_text(encoding="utf-8")
    except OSError:
        return HTMLResponse(
            f'<!doctype html><html lang="es"><meta charset="utf-8"><title>Interfaz no compilada</title>'
            f"<p>{MENSAJE_SIN_COMPILADO}</p></html>",
            status_code=503, headers={"Cache-Control": "no-store"},
        )
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


for _ruta in RUTAS_INTERFAZ:
    router.add_api_route(_ruta, _servir_index, methods=["GET"], response_class=HTMLResponse,
                         name=f"interfaz{_ruta.replace('/', '_')}")


async def _sin_compilado(scope, receive, send):
    await PlainTextResponse("No encontrado", status_code=404)(scope, receive, send)


def interfaz_estaticos():
    """Compilado en /static/app. Si falta el directorio, todo es 404 (y `/nueva` da 503): sin esto
    `StaticFiles` fallaría con un error interno en cada petición."""
    return StaticFiles(directory=DIST) if DIST.is_dir() else _sin_compilado
