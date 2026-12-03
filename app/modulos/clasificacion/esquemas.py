from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.comun import Esquema
from app.modulos.ia.saneador import clave_oculta

TipoPatron = Literal["exacto", "prefijo", "contiene"]
Patron = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
MAX_IDS = 500


class ReglaIn(Esquema):
    categoria_id: UUID
    tipo_patron: TipoPatron
    patron: Patron
    prioridad: int = Field(default=100, ge=0, le=10_000)
    aplicar_pendientes: bool = True  # aplica la regla a los movimientos sin categoría


class ReglaPatch(Esquema):
    categoria_id: UUID | None = None
    tipo_patron: TipoPatron | None = None
    patron: Patron | None = None
    prioridad: int | None = Field(default=None, ge=0, le=10_000)
    activa: bool | None = None


class ReglaOut(Esquema):
    id: UUID
    categoria_id: UUID
    naturaleza: str
    tipo_patron: TipoPatron
    patron: str
    prioridad: int
    origen: Literal["usuario", "correccion"]
    activa: bool
    creado_en: datetime
    aplicadas: int | None = None  # solo al crear: movimientos pendientes que la regla clasificó


Ids = Annotated[list[UUID], Field(min_length=1, max_length=MAX_IDS)]
Naturaleza = Literal["gasto", "ingreso"]


class TextoAprobado(Esquema):
    """Un texto saneado que el usuario vio en la previa y aprobó enviar."""

    texto: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    naturaleza: Naturaleza


class CategoriaAprobada(Esquema):
    """Un nombre de categoría que el usuario vio en la previa y aprobó enviar."""

    nombre: Annotated[str, StringConstraints(min_length=1, max_length=60)]
    naturaleza: Naturaleza


class PreviaIn(Esquema):
    ids: Ids
    reclasificar: bool = False


class ItemPrevia(Esquema):
    texto: str
    naturaleza: Naturaleza
    movimientos: int


class PreviaOut(Esquema):
    ia_estado: Literal["deshabilitada", "tope_agotado", "bloqueada"] | None
    items: list[ItemPrevia]
    categorias: list[CategoriaAprobada]  # nombres de categoría que también saldrían
    categorias_omitidas: int  # no se envían: contienen una palabra oculta, correo, URL o 4+ dígitos
    lotes: int
    sin_envio: int  # movimientos cuyo texto no se puede enviar (transferencias, pagos entre personas…)
    resueltos_sin_ia: int  # los resuelven una regla o una respuesta guardada


class CategoriasEnvioOut(Esquema):
    categorias: list[CategoriaAprobada]
    categorias_omitidas: int


class EjecutarIn(Esquema):
    ids: Ids
    usar_ia: bool = False
    reclasificar: bool = False
    # Con `usar_ia`, lo que el usuario vio en la previa es lo ÚNICO que puede salir hacia la IA.
    # Lista vacía = no enviar nada. Faltar = 422.
    textos: list[TextoAprobado] | None = Field(default=None, max_length=MAX_IDS)
    categorias: list[CategoriaAprobada] | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _exige_aprobacion(self):
        if self.usar_ia and (self.textos is None or self.categorias is None):
            raise ValueError("usar_ia exige la lista de textos y categorías aprobados")
        return self


class EjecutarOut(Esquema):
    ia_estado: Literal["usada", "cache", "deshabilitada", "tope_agotado", "no_disponible",
                       "respuesta_invalida"] | None
    procesados: int
    por_regla: int
    por_cache: int
    por_ia: int
    sugeridas: int
    sin_categoria: int
    textos_enviados: int
    textos_omitidos: int  # textos que necesitaban la IA y no salieron: no aprobados o ya no vigentes


Palabra = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


class PrivacidadIO(Esquema):
    palabras_ocultar: Annotated[list[Palabra], Field(max_length=100)]

    @model_validator(mode="after")
    def _sin_duplicados(self):
        vistos, unicas = set(), []
        for p in self.palabras_ocultar:
            clave = clave_oculta(p)
            if len(clave) < 2:  # «..», «a.» o «-_» no protegen nada y ocultarían de más
                raise ValueError("cada palabra necesita al menos 2 letras o dígitos")
            if clave not in vistos:
                vistos.add(clave)
                unicas.append(p)
        self.palabras_ocultar = unicas
        return self
