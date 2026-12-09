"""Aprobación explícita de lo que se envía a la IA en resúmenes y consejos (mismo principio que t4).

La previa muestra, por cada llamada, la entrada exacta que saldría; su `huella` (SHA-256 del
propósito, la versión del prompt y la entrada) es lo que el usuario aprueba. Al generar, el
servidor vuelve a construir la entrada y solo envía si su huella sigue aprobada. Sin aprobación no
sale nada.
"""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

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
