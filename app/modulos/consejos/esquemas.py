from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.comun import Esquema
from app.modulos.resumenes.esquemas import GenerarIn, IaEstado, PreviaIAOut

__all__ = ["ConsejoOut", "ConsejosOut", "EstadoIn", "GenerarIn", "PreviaIAOut"]

Regla = Literal["exceso_categoria", "presupuesto_superado", "suscripcion", "subida_recurrente"]


class ValorEvidencia(Esquema):
    clave: str
    etiqueta: str
    valor: str  # cadena decimal (dinero y porcentaje) o entero, tal como lo calculó el servidor
    tipo: Literal["dinero", "porcentaje", "entero"]


class CargoEvidencia(Esquema):
    id: str
    fecha: str
    importe: str


class EvidenciaConsejo(Esquema):
    """Lo que sustenta el consejo; la interfaz lo muestra siempre."""

    periodo: str
    periodo_base: list[str] | None = None
    categoria_id: str | None = None
    categoria_nombre: str | None = None
    comercio: str | None = None
    comercio_clave: str | None = None
    valores: list[ValorEvidencia]
    detalle: list[ValorEvidencia]
    intervalos_dias: list[int] | None = None
    formula: str
    umbral: str
    parametros: dict[str, Any]
    cargos: list[CargoEvidencia] | None = None
    transacciones: list[str]
    transacciones_total: int


class ConsejoOut(Esquema):
    id: UUID
    mes: str
    regla: Regla
    clave: str
    evidencia: EvidenciaConsejo
    texto: str  # con el HTML escapado: se muestra como texto, nunca como HTML
    origen: Literal["ia", "plantilla"]
    estado: Literal["activo", "descartado", "obsoleto"]
    actualizado_en: datetime


class ConsejosOut(Esquema):
    mes: str
    completo: bool
    estado: Literal["no_disponible", "sin_generar", "vigente", "desactualizado"]
    detectados: int  # consejos que las reglas detectan hoy
    items: list[ConsejoOut]
    ia_estado: IaEstado | None = None  # solo al generar


class EstadoIn(Esquema):
    estado: Literal["activo", "descartado"] = Field(description="descartar o restaurar")
