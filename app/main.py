"""Aplicación FastAPI. Arrancar con `uvicorn --factory app.main:crear_app`."""

import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import Config, obtener_config
from app.db import crear_fabrica, crear_motor, obtener_sesion
from app.errores import ErrorApi, registrar_errores
from app.modulos.categorias.rutas import router as categorias
from app.modulos.clasificacion.rutas import ajustes, clasificacion, reglas
from app.modulos.consejos.rutas import router as consejos
from app.modulos.cuentas.rutas import router as cuentas
from app.modulos.ia.proveedor import PRECIOS, ClaudeHaiku, ProveedorIA
from app.modulos.ia.rutas import router as ia_rutas
from app.modulos.ia.servicio import ServicioIA
from app.modulos.importacion import servicio as servicio_importacion
from app.modulos.importacion.rutas import importaciones, perfiles
from app.modulos.movimientos.rutas import router as transacciones
from app.modulos.prediccion.rutas import router as predicciones
from app.modulos.presupuestos.rutas import router as presupuestos
from app.modulos.resumenes.rutas import router as resumenes
from app.modulos.tablero.rutas import router as tablero
from app.seguridad import CabecerasSeguras, CapturarErrores, ProtegerEscrituras, RegistroAcceso
from app.umbrales import cargar as cargar_umbrales
from app.web import rutas as web

registro = logging.getLogger("gestor")
salud = APIRouter(tags=["salud"])


@salud.get("/salud")
def estado_salud(sesion: Annotated[Session, Depends(obtener_sesion, scope="function")]):
    try:
        sesion.execute(text("SELECT 1"))
    except Exception as e:
        raise ErrorApi(503, "base_datos_no_disponible", "Base de datos no disponible") from e
    return {"estado": "ok", "base_datos": "ok"}


def _crear_ia(fabrica, config: Config, proveedor: ProveedorIA | None) -> ServicioIA:
    """La clave solo se usa si la IA está habilitada, hay tope, el modelo tiene precio y hay clave.
    `proveedor` permite inyectar `IAFalsa` en las pruebas: nunca se llama al proveedor real."""
    if proveedor is None and config.ia_habilitada and config.ia_tope_usd_mensual > 0 \
            and config.ia_modelo in PRECIOS and config.anthropic_api_key.get_secret_value():
        proveedor = ClaudeHaiku(config.anthropic_api_key.get_secret_value(),
                                config.ia_timeout_segundos)
    return ServicioIA(fabrica, config, proveedor)


def crear_app(config: Config | None = None, proveedor_ia: ProveedorIA | None = None) -> FastAPI:
    config = config or obtener_config()
    motor = crear_motor(config.database_url)
    fabrica = crear_fabrica(motor)
    ia = _crear_ia(fabrica, config, proveedor_ia)

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        try:  # las previas vencidas se purgan al arrancar; un fallo no impide arrancar
            with fabrica.begin() as s:
                servicio_importacion.purgar_vencidas(s)
        except Exception:
            registro.warning("no se pudo purgar importaciones vencidas al arrancar")
        try:  # reservas de IA con más de 10 minutos pasan a «incierto» (arquitectura §9)
            ia.tope.recuperar_viejas()
        except Exception:
            registro.warning("no se pudieron recuperar reservas de IA al arrancar")
        yield
        motor.dispose()

    dev = config.es_desarrollo
    app = FastAPI(
        title="Gestor de finanzas", lifespan=ciclo,
        docs_url="/docs" if dev else None, redoc_url=None,
        openapi_url="/openapi.json" if dev else None,
    )
    app.state.config, app.state.fabrica, app.state.ia = config, fabrica, ia
    app.state.umbrales = cargar_umbrales(config.umbrales_archivo or None)
    registrar_errores(app)

    api = APIRouter(prefix="/api/v1")
    for r in (salud, cuentas, categorias, transacciones, presupuestos, perfiles, importaciones, tablero,
              reglas, clasificacion, ajustes, ia_rutas, resumenes, consejos, predicciones):
        api.include_router(r)
    app.include_router(api)
    app.include_router(web.router)
    if not web.interfaz_disponible():
        registro.warning("interfaz/dist no existe: las páginas responderán 503 (%s)", web.DIST)
    app.mount("/static/app", web.interfaz_estaticos(), name="static-app")

    # De dentro hacia fuera: escrituras, host de confianza, errores, cabeceras, registro. Sin CORS.
    app.add_middleware(
        ProtegerEscrituras, origenes=config.origenes, archivo_max=config.archivo_max_bytes,
        json_max=config.cuerpo_json_max_bytes,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.hosts)
    app.add_middleware(CapturarErrores)
    app.add_middleware(CabecerasSeguras, omitir_csp=("/docs",) if dev else ())
    app.add_middleware(RegistroAcceso)
    return app
