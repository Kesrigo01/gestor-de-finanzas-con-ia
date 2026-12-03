"""Regresión: si el commit falla, la respuesta no puede ser 2xx ni quedar nada guardado.

Se observa a nivel ASGI: `TestClient` se queda con el último `http.response.start` y ocultaría
una respuesta 2xx ya enviada antes del fallo.
"""

import asyncio
import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm.session import SessionTransaction

from app.config import Config
from app.main import crear_app
from pruebas.conftest import CABECERAS

SECRETO = "DESCRIPCION-SECRETA-555"


def llamar_asgi(app, ruta: str, cuerpo: dict):
    """Devuelve (mensajes_enviados, excepcion_propagada)."""
    datos = json.dumps(cuerpo).encode()
    cab = {"host": "localhost", "content-type": "application/json",
           "content-length": str(len(datos)), **{k.lower(): v for k, v in CABECERAS.items()}}
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
             "path": ruta, "raw_path": ruta.encode(), "query_string": b"", "root_path": "",
             "scheme": "http", "server": ("localhost", 80), "client": ("127.0.0.1", 1),
             "headers": [(k.encode(), v.encode()) for k, v in cab.items()]}
    enviados, entregado = [], False

    async def receive():
        nonlocal entregado
        if not entregado:
            entregado = True
            return {"type": "http.request", "body": datos, "more_body": False}
        await asyncio.sleep(3600)

    async def send(m):
        enviados.append(m)

    async def correr():
        try:
            await app(scope, receive, send)
        except Exception as e:  # noqa: BLE001
            return e

    return enviados, asyncio.run(correr())


@pytest.fixture
def commit_falla(monkeypatch):
    original = SessionTransaction.commit
    estado = {"error": None}

    def commit(self, *args, **kwargs):
        # flush() confirma una subtransacción interna: solo falla el commit real (raíz)
        if estado["error"] is not None and self._parent is None:
            raise estado["error"]
        return original(self, *args, **kwargs)

    monkeypatch.setattr(SessionTransaction, "commit", commit)
    return estado


def _verificar(mensajes, estado_esperado, codigo, motor_prop):
    inicios = [m for m in mensajes if m["type"] == "http.response.start"]
    assert [m["status"] for m in inicios] == [estado_esperado]  # una sola respuesta, no 2xx
    cabeceras = dict(inicios[0]["headers"])
    assert cabeceras[b"content-type"].startswith(b"application/problem+json")
    cuerpo = b"".join(m.get("body", b"") for m in mensajes if m["type"] == "http.response.body")
    assert json.loads(cuerpo)["codigo"] == codigo
    assert SECRETO.encode() not in cuerpo and b"98765" not in cuerpo
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT count(*) FROM transacciones")).scalar() == 0


@pytest.mark.parametrize("error,estado,codigo", [
    (OperationalError("COMMIT", None, Exception(f"{SECRETO} 98765.43")), 503,
     "base_datos_no_disponible"),
    (RuntimeError(f"{SECRETO} 98765.43"), 500, "error_interno"),
])
def test_commit_fallido_no_responde_2xx_ni_guarda(limpia, cuenta, commit_falla, motor_prop,
                                                  error, estado, codigo):
    app = crear_app(Config(database_url=limpia["url_app"]))
    commit_falla["error"] = error
    mensajes, _ = llamar_asgi(app, "/api/v1/transacciones", {
        "cuenta_id": cuenta["id"], "fecha": "2026-03-05", "importe": "-98765.43",
        "descripcion": SECRETO})
    commit_falla["error"] = None
    _verificar(mensajes, estado, codigo, motor_prop)


def test_toda_ruta_con_sesion_usa_alcance_funcion():
    """Garantía estructural: ninguna ruta (ni /salud) confirma después de responder."""
    from fastapi.routing import APIRoute

    from app.db import obtener_sesion
    from app.main import salud
    from app.modulos.categorias.rutas import router as categorias
    from app.modulos.cuentas.rutas import router as cuentas
    from app.modulos.importacion.rutas import importaciones, perfiles
    from app.modulos.movimientos.rutas import router as transacciones
    from app.modulos.presupuestos.rutas import router as presupuestos

    def recorrer(dep):
        yield dep
        for sub in dep.dependencies:
            yield from recorrer(sub)

    con_sesion = 0
    for router in (salud, cuentas, categorias, transacciones, presupuestos, perfiles, importaciones):
        for ruta in router.routes:
            if not isinstance(ruta, APIRoute):
                continue
            usos = [d for d in recorrer(ruta.dependant) if d.call is obtener_sesion]
            for d in usos:
                assert d.scope == "function", ruta.path
            con_sesion += bool(usos)
    assert con_sesion >= 20  # todas salvo POST /perfiles-csv/inspeccionar, que no usa la base


def test_error_interno_lleva_cabeceras_de_seguridad_y_se_registra_como_500(
        limpia, cuenta, commit_falla, motor_prop, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    app = crear_app(Config(database_url=limpia["url_app"]))
    commit_falla["error"] = RuntimeError(f"{SECRETO} 98765.43")
    mensajes, propagada = llamar_asgi(app, "/api/v1/transacciones", {
        "cuenta_id": cuenta["id"], "fecha": "2026-03-05", "importe": "-98765.43",
        "descripcion": SECRETO})
    commit_falla["error"] = None
    assert propagada is None  # no se propaga: no hay traza con valores
    inicio = next(m for m in mensajes if m["type"] == "http.response.start")
    cab = dict(inicio["headers"])
    assert inicio["status"] == 500
    assert b"default-src 'self'" in cab[b"content-security-policy"]
    assert cab[b"x-content-type-options"] == b"nosniff"
    assert cab[b"referrer-policy"] == b"no-referrer"
    assert cab[b"cache-control"] == b"no-store"
    todo = "\n".join(f"{r.name} {r.getMessage()} {r.exc_info}" for r in caplog.records)
    assert "POST /api/v1/transacciones 500" in todo
    assert SECRETO not in todo and "98765" not in todo and "RuntimeError" in todo
