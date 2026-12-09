from datetime import datetime
from typing import Literal
from uuid import UUID

from app.comun import Dinero, Esquema


class Advertencia(Esquema):
    codigo: Literal["sin_historia", "historia_insuficiente", "meses_sin_datos", "ultimo_mes_incompleto"]
    mensaje: str  # texto en español redactado por el servidor
    meses: list[str] | None = None


class Recurrente(Esquema):
    comercio: str
    valor: Dinero


class DetallePrediccion(Esquema):
    n_errores: int = 0  # errores de evaluación con origen móvil
    alfa: str | None = None
    recurrentes: list[Recurrente] = []
    resto: Dinero | None = None  # promedio de 3 meses sin los recurrentes


class FilaPrediccion(Esquema):
    ambito: Literal["total", "categoria", "sin_categoria"]
    categoria_id: UUID | None
    categoria_nombre: str | None
    metodo: Literal["sin_datos", "promedio_simple", "recurrentes_promedio", "suavizado_exponencial",
                    "suma_categorias"]
    valor: Dinero | None
    minimo: Dinero | None
    maximo: Dinero | None
    meses_historia: int
    advertencias: list[Advertencia]
    mae_modelo: Dinero | None
    mae_base: Dinero | None
    detalle: DetallePrediccion


class PrediccionOut(Esquema):
    mes: str
    moneda: Literal["COP"] = "COP"
    estado: Literal["sin_generar", "vigente", "desactualizado", "congelado"]
    generable: bool  # solo el mes siguiente al actual
    generada_en: datetime | None
    total: FilaPrediccion | None
    categorias: list[FilaPrediccion]
