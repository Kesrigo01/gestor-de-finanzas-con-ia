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
from app.modulos.cuentas.rutas import router as cuentas
from app.modulos.importacion import servicio as servicio_importacion
from app.modulos.importacion.rutas import importaciones, perfiles
from app.modulos.movimientos.rutas import router as transacciones
from app.modulos.presupuestos.rutas import router as presupuestos
from app.modulos.tablero.rutas import router as tablero
from app.seguridad import CabecerasSeguras, CapturarErrores, ProtegerEscrituras, RegistroAcceso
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


def crear_app(config: Config | None = None) -> FastAPI:
    config = config or obtener_config()
    motor = crear_motor(config.database_url)
    fabrica = crear_fabrica(motor)

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        try:  # las previas vencidas se purgan al arrancar; un fallo no impide arrancar
            with fabrica.begin() as s:
                servicio_importacion.purgar_vencidas(s)
        except Exception:
            registro.warning("no se pudo purgar importaciones vencidas al arrancar")
        yield
        motor.dispose()

    dev = config.es_desarrollo
    app = FastAPI(
        title="Gestor de finanzas", lifespan=ciclo,
        docs_url="/docs" if dev else None, redoc_url=None,
        openapi_url="/openapi.json" if dev else None,
    )
    app.state.config, app.state.fabrica = config, fabrica
    registrar_errores(app)

    api = APIRouter(prefix="/api/v1")
    for r in (salud, cuentas, categorias, transacciones, presupuestos, perfiles, importaciones, tablero):
        api.include_router(r)
    app.include_router(api)
    app.include_router(web.router)
    app.mount("/static", web.estaticos, name="static")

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
