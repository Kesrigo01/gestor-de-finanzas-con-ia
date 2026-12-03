"""Motor y sesiones de SQLAlchemy (síncrono)."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def crear_motor(url: str) -> Engine:
    # hide_parameters: los errores de SQL no deben filtrar importes ni descripciones a los logs.
    return create_engine(url, hide_parameters=True, pool_pre_ping=True, pool_size=5)


def crear_fabrica(motor: Engine) -> sessionmaker[Session]:
    return sessionmaker(motor, expire_on_commit=False)


def obtener_sesion(request: Request) -> Iterator[Session]:
    """Una transacción por petición: confirma al terminar, revierte ante cualquier error.

    Debe inyectarse con `Depends(obtener_sesion, scope="function")`: con el alcance por defecto
    ("request") FastAPI ejecuta el código posterior al `yield` (el commit) DESPUÉS de enviar la
    respuesta, y un fallo del commit dejaría al cliente con un 2xx de algo no guardado.
    """
    with request.app.state.fabrica.begin() as sesion:
        yield sesion
