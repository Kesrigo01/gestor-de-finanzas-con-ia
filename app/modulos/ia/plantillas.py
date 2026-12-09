"""Plantillas con marcadores `{{nombre}}` (arquitectura §7).

La IA nunca recibe importes: devuelve una plantilla con marcadores y el código sustituye los
valores exactos calculados por SQL/Decimal. `validar_plantilla` rechaza todo lo que no sea prosa
con marcadores permitidos: marcadores desconocidos o ausentes, dígitos, `%`, numerales en palabras
y caracteres que no son texto llano. `renderizar` sustituye y escapa el HTML.
"""

import html
import re
import unicodedata
from collections.abc import Iterable, Mapping

from app.modulos.ia.validador import ErrorValidacion

MARCADOR = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
_PALABRA = re.compile(r"[^\W\d_]+")
_PROHIBIDOS = set("<>&@%{}\\`")
_FORMAS_NUMERAL = re.compile(
    r"^(?:veinti\w+|(?:treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa)y\w+)$")
_URL = re.compile(r"https?|www|\.com\b", re.IGNORECASE)
MIN_CARACTERES = 20


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def validar_plantilla(plantilla: object, permitidos: Iterable[str], obligatorios: Iterable[str],
                      numerales: Iterable[str], *, max_caracteres: int = 600) -> str:
    """Devuelve la plantilla normalizada (espacios colapsados) o lanza ErrorValidacion."""
    if not isinstance(plantilla, str):
        raise ErrorValidacion("plantilla_no_texto")
    texto = " ".join(unicodedata.normalize("NFKC", plantilla).split())
    if not MIN_CARACTERES <= len(texto) <= max_caracteres:
        raise ErrorValidacion("plantilla_longitud")
    permitidos, obligatorios = set(permitidos), set(obligatorios)
    usados = set()
    for m in MARCADOR.finditer(texto):
        if m.group(1) not in permitidos:
            raise ErrorValidacion("marcador_desconocido")
        usados.add(m.group(1))
    if not obligatorios <= usados:
        raise ErrorValidacion("marcador_faltante")
    prosa = MARCADOR.sub(" ", texto)
    for c in prosa:
        if c.isdigit() or unicodedata.category(c) in ("Nd", "Nl", "No"):
            raise ErrorValidacion("digito")
        if c in _PROHIBIDOS or unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs"):
            raise ErrorValidacion("caracter_prohibido")
    if _URL.search(prosa):
        raise ErrorValidacion("enlace")
    numerales = {_sin_acentos(n).lower() for n in numerales}
    for palabra in _PALABRA.findall(prosa):
        clave = _sin_acentos(palabra).lower()
        if clave in numerales or _FORMAS_NUMERAL.match(clave):
            raise ErrorValidacion("numeral_en_palabras")
    return texto


def renderizar(plantilla: str, valores: Mapping[str, str]) -> str:
    """Sustituye cada marcador por su valor y escapa el HTML del resultado completo."""
    def sustituir(m: re.Match) -> str:
        return valores[m.group(1)]

    return html.escape(MARCADOR.sub(sustituir, plantilla), quote=True)


def marcadores(plantilla: str) -> set[str]:
    return {m.group(1) for m in MARCADOR.finditer(plantilla)}
