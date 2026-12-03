"""Normalización de texto (arquitectura §5 y §6)."""

import re
import unicodedata

_ESPACIOS = re.compile(r"\s+")
_DIGITOS = re.compile(r"\d{4,}")


def normalizar_descripcion(texto: str) -> str:
    """Para la huella: NFKC, mayúsculas, espacios colapsados. No quita dígitos."""
    return _ESPACIOS.sub(" ", unicodedata.normalize("NFKC", texto).upper()).strip()


def comercio_normalizado(texto: str) -> str:
    """Clave de clasificación: sin acentos, sin secuencias de 4+ dígitos. No sirve para deduplicar."""
    base = unicodedata.normalize("NFKD", normalizar_descripcion(texto))
    sin_acentos = "".join(c for c in base if not unicodedata.combining(c))
    return _ESPACIOS.sub(" ", _DIGITOS.sub(" ", sin_acentos)).strip()[:160]
