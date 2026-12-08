from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import StringConstraints

from app.comun import Esquema

Recortado80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]

TipoCuenta = Literal["ahorros", "corriente", "tarjeta", "efectivo", "otra"]


class CuentaIn(Esquema):
    nombre: Recortado80
    tipo: TipoCuenta
    moneda: Literal["COP"] = "COP"


class CuentaPatch(Esquema):
    nombre: Recortado80 | None = None
    tipo: TipoCuenta | None = None
    activa: bool | None = None


class CuentaOut(Esquema):
    id: UUID
    nombre: str
    tipo: TipoCuenta
    moneda: str
    activa: bool
    creado_en: datetime
