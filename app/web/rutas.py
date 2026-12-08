"""Interfaz React (ADR 0002): compilado estático de interfaz/ servido en las URL de la aplicación."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

RAIZ = Path(__file__).resolve().parent
ESTATICOS = RAIZ / "estaticos"
estaticos = StaticFiles(directory=ESTATICOS)

router = APIRouter(include_in_schema=False)


# Local: <repo>/interfaz/dist. Contenedor: /srv/interfaz/dist (misma ruta relativa a `app/`).
DIST = RAIZ.parents[1] / "interfaz" / "dist"
# Lista explícita, sin comodín: cualquier otra ruta sigue en 404 y `/api` nunca devuelve HTML.
RUTAS_INTERFAZ = (
    "/", "/movimientos", "/presupuestos", "/importar", "/cuentas",
    "/categorias", "/reglas", "/clasificacion", "/ajustes",
)
# Prefijo antiguo de convivencia (/nueva/...): se redirige a la ruta equivalente para no romper marcadores.
PREFIJO_ANTIGUO = "/nueva"
# Página «Privacidad» de la interfaz anterior: ahora vive en Ajustes.
REDIRECCIONES = {"/privacidad": "/ajustes"}
MENSAJE_SIN_COMPILADO = (
    "La interfaz no está compilada: falta interfaz/dist/index.html. "
    "Ejecute `npm ci && npm run build` en interfaz/ (o reconstruya la imagen Docker)."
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


def _redireccion(destino: str):
    def redirigir(request: Request):
        consulta = request.url.query
        return RedirectResponse(destino + (f"?{consulta}" if consulta else ""), status_code=308)

    return redirigir


for _ruta in RUTAS_INTERFAZ:
    _antigua = PREFIJO_ANTIGUO + ("" if _ruta == "/" else _ruta)
    router.add_api_route(_antigua, _redireccion(_ruta), methods=["GET", "HEAD"],
                         name=f"redireccion{_antigua.replace('/', '_')}")
for _antigua, _ruta in REDIRECCIONES.items():
    router.add_api_route(_antigua, _redireccion(_ruta), methods=["GET", "HEAD"],
                         name=f"redireccion{_antigua.replace('/', '_')}")


async def _sin_compilado(scope, receive, send):
    await PlainTextResponse("No encontrado", status_code=404)(scope, receive, send)


def interfaz_estaticos():
    """Compilado en /static/app. Si falta el directorio, todo es 404 (y las páginas dan 503): sin esto
    `StaticFiles` fallaría con un error interno en cada petición."""
    return StaticFiles(directory=DIST) if DIST.is_dir() else _sin_compilado
