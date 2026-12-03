"""Huella y ocurrencia (arquitectura §5, Deduplicación). Funciones puras."""

import hashlib
import json
from decimal import Decimal
from uuid import UUID

from app.texto import normalizar_descripcion

VERSION_HUELLA = 1  # versión del algoritmo de huella (no del perfil CSV)


def calcular_huella(
    cuenta_id: UUID, fecha, importe: Decimal, descripcion: str, referencia: str | None,
    referencia_unica: bool,
) -> str:
    if referencia_unica and referencia:
        datos = [VERSION_HUELLA, str(cuenta_id), "ref", referencia]
    else:
        datos = [
            VERSION_HUELLA, str(cuenta_id), fecha.isoformat(), format(importe, "f"),
            normalizar_descripcion(descripcion), referencia,
        ]
    canonico = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonico.encode()).hexdigest()


def asignar_ocurrencias(huellas: list[str | None], referencia_unica: list[bool]) -> list[tuple]:
    """Para cada fila: (ocurrencia, repetida_en_archivo).

    Orden 1..n de cada huella repetida dentro del archivo. Con referencia única la ocurrencia
    es siempre 1 y las repeticiones se marcan como duplicadas en el archivo.
    """
    vistas: dict[str, int] = {}
    resultado = []
    for h, unica in zip(huellas, referencia_unica, strict=True):
        if h is None:
            resultado.append((None, False))
            continue
        vistas[h] = vistas.get(h, 0) + 1
        if unica:
            resultado.append((1, vistas[h] > 1))
        else:
            resultado.append((vistas[h], False))
    return resultado
