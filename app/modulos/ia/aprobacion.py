"""Aprobación explícita de lo que se envía a la IA en resúmenes y consejos (mismo principio que t4).

La previa muestra, por cada llamada, la entrada exacta que saldría; su `huella` (SHA-256 del
propósito, la versión del prompt y la entrada) es lo que el usuario aprueba. Al generar, el
servidor vuelve a construir la entrada y solo envía si su huella sigue aprobada. Sin aprobación no
sale nada.
"""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.errores import ErrorApi
from app.modelos import RespuestaIA
from app.modulos.ia.servicio import ServicioIA

BLOQUEADA = ("deshabilitada", "tope_agotado", "bloqueada")


def huella(proposito: str, version: str, entrada: dict) -> str:
    cuerpo = json.dumps({"p": proposito, "v": version, "e": entrada}, ensure_ascii=False,
                        sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(cuerpo.encode()).hexdigest()


def estado_uso(fabrica: sessionmaker[Session], ia: ServicioIA) -> dict:
    """Estado de la IA este mes: la previa lo muestra (aviso al 80 %, agotada, apagada)."""
    with fabrica.begin() as s:
        c = ia.consumo(s)
    return {"ia_estado": c["estado"] if c["estado"] in BLOQUEADA else None,
            "ia_motivo": c["motivo"], "aviso_80": bool(c["aviso_80"] and c["estado"] == "activa"),
            "porcentaje_usado": c["porcentaje_usado"]}


def id_respuesta(s: Session, usuario_id: UUID, clave: str) -> UUID | None:
    return s.scalar(select(RespuestaIA.id).where(RespuestaIA.usuario_id == usuario_id,
                                                 RespuestaIA.clave == clave))


@contextmanager
def candado_generacion(fabrica: sessionmaker[Session], usuario_id: UUID, mes: str, proposito: str
                       ) -> Iterator[None]:
    """Un solo `generar` con IA a la vez por usuario, mes y propósito (doble clic, dos pestañas).

    Bloqueo asesor de SESIÓN en una conexión propia en autocommit: no hay transacción abierta
    mientras se espera al proveedor, y si el proceso muere la conexión suelta el bloqueo. Si ya hay
    otra generación en curso responde 409 en lugar de esperar."""
    conexion = fabrica.kw["bind"].connect().execution_options(isolation_level="AUTOCOMMIT")
    clave = func.hashtextextended(f"generar:{proposito}:{usuario_id}:{mes}", 0)
    try:
        if not conexion.scalar(select(func.pg_try_advisory_lock(clave))):
            raise ErrorApi(409, "generacion_en_curso",
                           "Ya hay una generación con IA en curso para este mes: espere a que termine")
        try:
            yield
        finally:
            conexion.scalar(select(func.pg_advisory_unlock(clave)))
    finally:
        conexion.close()
