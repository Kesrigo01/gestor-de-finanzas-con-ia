from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import PlainSerializer

from app.comun import Dinero, Esquema

# Porcentaje con un decimal calculado por SQL; en JSON siempre cadena ("-12.5") o nulo.
Porcentaje = Annotated[Decimal, PlainSerializer(lambda d: format(d, "f"), return_type=str)]


class Variacion(Esquema):
    anterior: Dinero | None  # nulo si el mes anterior no tiene movimientos
    diferencia: Dinero | None
    porcentaje: Porcentaje | None  # nulo si la base es <= 0


class Comparacion(Esquema):
    mes_anterior: str
    anterior_tiene_datos: bool
    ingreso: Variacion
    gasto: Variacion
    balance: Variacion


class CategoriaGasto(Esquema):
    categoria_id: UUID | None  # nulo = «Sin categoría»
    nombre: str
    gasto: Dinero
    anterior: Dinero
    diferencia: Dinero
    porcentaje: Porcentaje | None


class LineaPresupuesto(Esquema):
    categoria_id: UUID
    nombre: str
    presupuesto: Dinero
    gastado: Dinero
    restante: Dinero
    porcentaje_usado: Porcentaje | None
    excedido: bool


class Pendiente(Esquema):
    """Resumen, consejos y previsto aún no existen (t5 y t6): nunca se inventan datos."""

    estado: Literal["no_disponible"] = "no_disponible"


class DashboardOut(Esquema):
    mes: str
    moneda: Literal["COP"] = "COP"
    parcial: bool  # mes en curso: se compara con el mes anterior completo
    tiene_datos: bool
    ingreso: Dinero
    gasto: Dinero
    balance: Dinero
    comparacion: Comparacion
    categorias: list[CategoriaGasto]
    presupuestos: list[LineaPresupuesto]
    resumen: Pendiente = Pendiente()
    consejos: Pendiente = Pendiente()
    prevision: Pendiente = Pendiente()


class PuntoEvolucion(Esquema):
    mes: str
    tiene_datos: bool
    ingreso: Dinero | None  # nulo = mes sin datos (no es cero)
    gasto: Dinero | None
    balance: Dinero | None


class EvolucionOut(Esquema):
    desde: str
    hasta: str
    moneda: Literal["COP"] = "COP"
    meses: list[PuntoEvolucion]


class PuntoRealPrevisto(Esquema):
    mes: str
    tiene_datos: bool
    real: Dinero | None
    previsto: Dinero | None = None  # t6


class RealPrevistoOut(Esquema):
    desde: str
    hasta: str
    moneda: Literal["COP"] = "COP"
    previsto_estado: Literal["no_disponible"] = "no_disponible"
    meses: list[PuntoRealPrevisto]
