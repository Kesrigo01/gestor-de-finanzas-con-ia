"""Validador de la salida de la IA (arquitectura §6 y §9).

El esquema JSON de la API solo restringe la forma; aquí se comprueban las reglas de negocio con
Pydantic: ítems completos y sin repetir, códigos que existen y naturaleza coincidente (las
categorías ofrecidas en el lote son solo las de esa naturaleza).
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

CONFIANZA = {"alta": "0.900", "media": "0.700", "baja": "0.400"}


class ErrorValidacion(ValueError):
    pass


class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item: str = Field(max_length=10)
    categoria: str | None = Field(default=None, max_length=10)
    confianza: Literal["alta", "media", "baja"]


class _Respuesta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resultados: list[_Item] = Field(max_length=20)


ESQUEMA_CLASIFICACION = {
    "type": "object",
    "properties": {
        "resultados": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "item": {"type": "string"},
                    "categoria": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "confianza": {"type": "string", "enum": ["alta", "media", "baja"]},
                },
                "required": ["item", "categoria", "confianza"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["resultados"],
    "additionalProperties": False,
}


def validar_clasificacion(datos: object, items: set[str], categorias: set[str]
                          ) -> dict[str, tuple[str | None, str]]:
    """Devuelve `{item: (codigo_categoria|None, 'alta'|'media'|'baja')}` o lanza ErrorValidacion."""
    try:
        r = _Respuesta.model_validate(datos)
    except ValidationError as e:
        raise ErrorValidacion("forma_invalida") from e
    vistos: dict[str, tuple[str | None, str]] = {}
    for i in r.resultados:
        if i.item not in items:
            raise ErrorValidacion("item_desconocido")
        if i.item in vistos:
            raise ErrorValidacion("item_repetido")
        if i.categoria is not None and i.categoria not in categorias:
            raise ErrorValidacion("categoria_desconocida")
        vistos[i.item] = (i.categoria, i.confianza)
    if set(vistos) != items:
        raise ErrorValidacion("items_faltantes")
    return vistos
