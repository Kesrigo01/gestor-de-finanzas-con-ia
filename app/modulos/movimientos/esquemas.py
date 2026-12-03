from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import StringConstraints

from app.comun import Dinero, Esquema, FechaRazonable

Recortado300 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]

Tipo = Literal["gasto", "ingreso", "transferencia"]


class TransaccionIn(Esquema):
    cuenta_id: UUID
    categoria_id: UUID | None = None
    fecha: FechaRazonable
    importe: Dinero
    tipo: Tipo | None = None  # si falta: por signo (negativo gasto, positivo ingreso)
    descripcion: Recortado300


class TransaccionPatch(Esquema):
    categoria_id: UUID | None = None
    fecha: FechaRazonable | None = None
    importe: Dinero | None = None
    tipo: Tipo | None = None
    descripcion: Recortado300 | None = None
    # Con `true` (por defecto), cambiar la categoría crea o actualiza la regla exacta del comercio.
    recordar: bool = True


class AceptarSugerenciaIn(Esquema):
    recordar: bool = True


class TransaccionOut(Esquema):
    id: UUID
    cuenta_id: UUID
    categoria_id: UUID | None
    importacion_id: UUID | None
    fecha: date
    importe: Dinero
    tipo: Tipo
    descripcion: str
    origen: str
    origen_categoria: str
    confianza: Decimal | None
    regla_id: UUID | None = None
    categoria_sugerida_id: UUID | None = None
    confianza_sugerida: Decimal | None = None
    anulada_en: datetime | None
