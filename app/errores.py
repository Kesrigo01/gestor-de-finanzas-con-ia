"""Errores `application/problem+json` con `codigo`, sin datos financieros."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

registro = logging.getLogger("gestor.errores")


class ErrorApi(Exception):
    def __init__(self, estado: int, codigo: str, titulo: str):
        self.estado, self.codigo, self.titulo = estado, codigo, titulo


def no_encontrado(recurso: str = "recurso") -> ErrorApi:
    return ErrorApi(404, "no_encontrado", f"{recurso} no encontrado")


def problema(estado: int, codigo: str, titulo: str, extra: dict | None = None) -> JSONResponse:
    cuerpo = {"type": "about:blank", "title": titulo, "status": estado, "codigo": codigo}
    if extra:
        cuerpo.update(extra)
    return JSONResponse(cuerpo, status_code=estado, media_type="application/problem+json")


def registrar_errores(app: FastAPI) -> None:
    @app.exception_handler(ErrorApi)
    async def _api(_: Request, e: ErrorApi):
        return problema(e.estado, e.codigo, e.titulo)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, e: RequestValidationError):
        # Solo ubicación y tipo del error: nunca el valor recibido.
        campos = [
            {"campo": ".".join(str(p) for p in err["loc"] if p != "body"), "tipo": err["type"]}
            for err in e.errors()
        ]
        return problema(422, "validacion", "Datos inválidos", {"errores": campos})

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, e: StarletteHTTPException):
        codigos = {404: "no_encontrado", 405: "metodo_no_permitido", 403: "prohibido"}
        return problema(e.status_code, codigos.get(e.status_code, "error_http"), "Solicitud no válida")

    @app.exception_handler(IntegrityError)
    async def _integridad(_: Request, __: IntegrityError):
        return problema(409, "conflicto", "La operación entra en conflicto con datos existentes")

    @app.exception_handler(OperationalError)
    async def _operacional(_: Request, __: OperationalError):
        registro.error("error operacional de base de datos")
        return problema(503, "base_datos_no_disponible", "Base de datos no disponible")
