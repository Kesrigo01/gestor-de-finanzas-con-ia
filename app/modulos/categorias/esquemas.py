from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import StringConstraints

from app.comun import Esquema

Recortado60 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]

Naturaleza = Literal["gasto", "ingreso"]


class CategoriaIn(Esquema):
    nombre: Recortado60
    naturaleza: Naturaleza


class CategoriaPatch(Esquema):
    nombre: Recortado60 | None = None
    activa: bool | None = None


class CategoriaOut(Esquema):
    id: UUID
    nombre: str
    naturaleza: Naturaleza
    activa: bool
    creado_en: datetime
