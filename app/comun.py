"""Tipos y utilidades compartidas: dinero, paginación con cursor, meses."""

import base64
import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any
from uuid import UUID

from fastapi import Query
from pydantic import BaseModel, BeforeValidator, ConfigDict, PlainSerializer
from sqlalchemy import Select, and_, or_
from sqlalchemy.orm import Session

from app.errores import ErrorApi

MAX_ABS = Decimal("9999999999999999.99")  # numeric(18,2)


def _a_dinero(valor: Any) -> Decimal:
    """Entrada JSON: solo cadenas (un float jamás es dinero). `Decimal` solo llega desde la BD."""
    if isinstance(valor, Decimal):
        d = valor
    elif isinstance(valor, str):
        try:
            d = Decimal(valor.strip())
        except InvalidOperation as e:
            raise ValueError("importe inválido") from e
    else:
        raise ValueError("el dinero debe enviarse como cadena")
    if not d.is_finite() or d != d.quantize(Decimal("0.01")) or abs(d) > MAX_ABS:
        raise ValueError("importe fuera de rango o con más de 2 decimales")
    return d.quantize(Decimal("0.01"))


Dinero = Annotated[
    Decimal,
    BeforeValidator(_a_dinero),
    PlainSerializer(lambda d: format(d, "f"), return_type=str),
]


class Esquema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class Pagina[T](BaseModel):
    items: list[T]
    siguiente: str | None = None


def limite_query(limite: Annotated[int, Query(ge=1, le=200)] = 50) -> int:
    return limite


def mes_a_fecha(mes: str) -> date:
    try:
        return datetime.strptime(mes, "%Y-%m").date()
    except ValueError as e:
        raise ErrorApi(422, "mes_invalido", "El mes debe tener formato AAAA-MM") from e


def fecha_a_mes(f: date) -> str:
    return f"{f.year:04d}-{f.month:02d}"


def _codificar(valores: list) -> str:
    plano = [v.isoformat() if isinstance(v, date | datetime) else str(v) for v in valores]
    return base64.urlsafe_b64encode(json.dumps(plano).encode()).decode()


def _decodificar(cursor: str) -> list[str]:
    try:
        datos = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        if not isinstance(datos, list) or len(datos) != 2:
            raise ValueError
        return [str(x) for x in datos]
    except ValueError as e:
        raise ErrorApi(422, "cursor_invalido", "Cursor inválido") from e


def paginar(
    sesion: Session, consulta: Select, columna, id_col, limite: int, cursor: str | None,
    descendente: bool = False,
) -> tuple[list, str | None]:
    """Paginación por cursor (keyset) ordenada por (columna, id). Devuelve (filas, siguiente)."""
    if cursor:
        valor, ident = _decodificar(cursor)
        try:
            tipo = columna.type.python_type
            if tipo is date:
                valor = date.fromisoformat(valor)
            elif tipo is datetime:
                valor = datetime.fromisoformat(valor)
            elif tipo is int:
                valor = int(valor)
            elif tipo is UUID:
                valor = UUID(valor)
            ident = UUID(ident)
        except ValueError as e:
            raise ErrorApi(422, "cursor_invalido", "Cursor inválido") from e
        if descendente:
            cond = or_(columna < valor, and_(columna == valor, id_col < ident))
        else:
            cond = or_(columna > valor, and_(columna == valor, id_col > ident))
        consulta = consulta.where(cond)
    orden = (columna.desc(), id_col.desc()) if descendente else (columna.asc(), id_col.asc())
    filas = list(sesion.scalars(consulta.order_by(*orden).limit(limite + 1)))
    siguiente = None
    if len(filas) > limite:
        filas = filas[:limite]
        ultima = filas[-1]
        siguiente = _codificar([getattr(ultima, columna.key), ultima.id])
    return filas, siguiente
