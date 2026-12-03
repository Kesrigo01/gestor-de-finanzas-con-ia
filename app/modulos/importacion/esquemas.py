from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from app.comun import Dinero, Esquema
from app.modulos.clasificacion.esquemas import CategoriaAprobada, TextoAprobado
from app.modulos.importacion.perfil import ConfigCsv

Recortado80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class PerfilIn(Esquema):
    nombre: Recortado80
    configuracion: ConfigCsv


class PerfilPut(Esquema):
    configuracion: ConfigCsv


class PerfilOut(Esquema):
    id: UUID
    nombre: str
    version: int
    activo: bool
    configuracion: ConfigCsv
    creado_en: datetime


class InspeccionOut(Esquema):
    columnas: list[str]
    filas: list[list[str]]
    sugerido: dict[str, str]


class ImportacionOut(Esquema):
    id: UUID
    cuenta_id: UUID
    perfil_id: UUID
    estado: Literal["previa", "confirmada", "descartada"]
    total: int
    nuevas: int
    duplicadas: int
    errores: int
    posibles_duplicadas: int | None = None  # solo mientras es previa
    expira_en: datetime
    confirmada_en: datetime | None


class CandidataOut(Esquema):
    """Movimiento existente con el que coincide una posible duplicada."""

    fecha: date
    descripcion: str
    importe: Dinero


class FilaOut(Esquema):
    numero: int
    fecha: date | None
    importe: Dinero | None
    tipo: str | None
    descripcion: str | None
    estado: str
    accion: str | None
    transaccion_candidata_id: UUID | None
    enviar_ia: bool
    error_codigo: str | None
    candidata: CandidataOut | None = None  # solo en el listado de filas
    # Texto saneado EXACTO que se enviaría a la IA si ninguna regla ni respuesta guardada lo
    # resuelve. Nulo si la IA está deshabilitada o la fila no se enviaría nunca.
    texto_ia: str | None = None


class FilaPatch(Esquema):
    accion: Literal["importar", "omitir", "vincular"] | None = None
    enviar_ia: bool | None = None
    tipo: Literal["gasto", "ingreso", "transferencia"] | None = None


class ConfirmarIn(Esquema):
    aceptar_errores: bool = False
    # Textos y categorías que el usuario vio en la previa y aprobó enviar a la IA. Sin ellos no
    # se envía nada. Una fila con `enviar_ia=false` no se envía aunque su texto esté en la lista.
    textos_ia: list[TextoAprobado] | None = Field(default=None, max_length=10_000)
    categorias_ia: list[CategoriaAprobada] | None = Field(default=None, max_length=200)
