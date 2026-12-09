from datetime import date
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


class PresupuestoTotal(Esquema):
    """Presupuesto usado: solo categorías con presupuesto > 0 (0 = «sin tope»)."""

    presupuesto: Dinero
    gastado: Dinero
    restante: Dinero
    porcentaje_usado: Porcentaje
    excedido: bool
    categorias: list[str]  # nombres incluidos en la suma


class ParteDistribucion(Esquema):
    tipo: Literal["categoria", "sin_categoria", "otras"]
    categoria_id: UUID | None
    nombre: str
    gasto: Dinero
    participacion: Porcentaje  # un decimal; las partes suman exactamente 100.0


class Distribucion(Esquema):
    """Cuatro mayores gastos netos positivos y «Otras»."""

    partes: list[ParteDistribucion]
    excluidas: int  # categorías con reembolso neto, fuera del reparto


class Clasificacion(Esquema):
    clasificables: int  # gastos e ingresos vivos del mes
    pendientes: int  # sin categoría
    porcentaje_clasificado: Porcentaje | None  # nulo si no hay clasificables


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
    presupuesto_total: PresupuestoTotal | None  # nulo sin presupuestos con tope
    distribucion: Distribucion
    clasificacion: Clasificacion
    resumen: Pendiente = Pendiente()
    consejos: Pendiente = Pendiente()
    prevision: Pendiente = Pendiente()


class PuntoEvolucion(Esquema):
    mes: str
    tiene_datos: bool
    ingreso: Dinero | None  # nulo = mes sin datos (no es cero)
    gasto: Dinero | None
    balance: Dinero | None


class Promedios(Esquema):
    ingreso: Dinero
    gasto: Dinero
    balance: Dinero
    meses_incluidos: int  # meses con datos y completos (se excluye el mes en curso)


class EvolucionOut(Esquema):
    desde: str
    hasta: str
    moneda: Literal["COP"] = "COP"
    meses: list[PuntoEvolucion]
    promedios: Promedios | None  # nulo si ningún mes cumple


class PuntoRealPrevisto(Esquema):
    mes: str
    tiene_datos: bool
    real: Dinero | None
    parcial: bool = False  # el mes en curso: el real es parcial
    previsto: Dinero | None = None  # total previsto congelado del mes
    previsto_minimo: Dinero | None = None
    previsto_maximo: Dinero | None = None


class RealPrevistoOut(Esquema):
    desde: str
    hasta: str
    moneda: Literal["COP"] = "COP"
    previsto_estado: Literal["disponible", "no_disponible"] = "no_disponible"
    meses: list[PuntoRealPrevisto]


class DiaCalendario(Esquema):
    fecha: date
    semana: int  # fila: semana del mes desde 1 (lunes a domingo)
    dia_semana: int  # columna: 0 = lunes ... 6 = domingo
    gasto: Dinero  # gasto neto del día (un reembolso neto es negativo)
    movimientos: int
    nivel: Literal[0, 1, 2, 3, 4]


class CalendarioOut(Esquema):
    mes: str
    moneda: Literal["COP"] = "COP"
    maximo: Dinero  # mayor gasto neto diario positivo del mes; 0.00 si no hay
    dias: list[DiaCalendario]  # solo los días del mes
