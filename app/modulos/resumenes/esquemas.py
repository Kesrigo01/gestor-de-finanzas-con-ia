from datetime import datetime
from typing import Literal

from pydantic import Field

from app.comun import Dinero, Esquema
from app.modulos.tablero.esquemas import Porcentaje

IaEstado = Literal["usada", "cache", "deshabilitada", "tope_agotado", "bloqueada", "no_disponible",
                   "respuesta_invalida"]
IaBloqueo = Literal["deshabilitada", "tope_agotado", "bloqueada"]


class VariacionResumen(Esquema):
    anterior: Dinero | None
    diferencia: Dinero | None
    porcentaje: Porcentaje | None


class ComparacionResumen(Esquema):
    ingreso: VariacionResumen
    gasto: VariacionResumen
    balance: VariacionResumen


class CategoriaResumen(Esquema):
    nombre: str
    gasto: Dinero
    anterior: Dinero
    diferencia: Dinero | None
    porcentaje: Porcentaje | None


class DatosResumen(Esquema):
    """Las cifras exactas (SQL/Decimal) sobre las que se redactó el texto."""

    mes: str
    parcial: bool
    tiene_datos: bool
    mes_anterior: str
    anterior_tiene_datos: bool
    ingreso: Dinero
    gasto: Dinero
    balance: Dinero
    comparacion: ComparacionResumen
    categorias: list[CategoriaResumen]


class ResumenOut(Esquema):
    mes: str
    estado: Literal["sin_generar", "vigente", "desactualizado"]
    desactualizado: bool
    datos: DatosResumen
    texto: str | None  # con el HTML escapado: se muestra como texto, nunca como HTML
    origen: Literal["ia", "plantilla"] | None
    ia_estado: IaEstado | None
    generado_en: datetime | None


class SolicitudPrevia(Esquema):
    proposito: str
    sistema: str  # instrucciones fijas que acompañan a la entrada
    entrada: dict  # exactamente lo variable que saldría hacia la IA
    huella: str  # lo que se aprueba


class PreviaIAOut(Esquema):
    ia_estado: IaBloqueo | None  # nulo = el envío es posible, previa aprobación
    ia_motivo: str | None
    aviso_80: bool
    porcentaje_usado: int
    solicitudes: list[SolicitudPrevia]


class GenerarIn(Esquema):
    usar_ia: bool = False
    # Huellas de la previa que el usuario aprobó; sin ellas (o si cambiaron) no se envía nada.
    aprobadas: list[str] = Field(default_factory=list, max_length=50)
