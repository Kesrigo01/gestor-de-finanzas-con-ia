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
_ROMANO = re.compile(r"^[IVXLCDM]+$")
_URL = re.compile(r"https?|www|\.com\b", re.IGNORECASE)
MIN_CARACTERES = 20


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


# Prosa: letras latinas (Latin básico, Latin-1 y Latin Extendido-A), espacios y puntuación básica.
# Así no pasan ideogramas numéricos (三, 千) ni letras de otros alfabetos.
_PUNTUACION = set(" .,;:¡!¿?()«»\"'-–—…")
_NO_LETRA = {"ª", "º", "µ"}  # indicadores ordinales y micro: son letras Unicode pero no prosa


def _permitido(c: str) -> bool:
    if c in _PUNTUACION:
        return True
    return c.isalpha() and ord(c) <= 0x17F and c not in _NO_LETRA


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
        if c.isdigit() or c.isnumeric() or unicodedata.category(c) in ("Nd", "Nl", "No"):
            raise ErrorValidacion("digito")
        if c in _PROHIBIDOS or unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs"):
            raise ErrorValidacion("caracter_prohibido")
        if not _permitido(c):
            raise ErrorValidacion("caracter_prohibido")
    if _URL.search(prosa):
        raise ErrorValidacion("enlace")
    numerales = {_sin_acentos(n).lower() for n in numerales}
    for palabra in _PALABRA.findall(prosa):
        clave = _sin_acentos(palabra).lower()
        if clave in numerales or _FORMAS_NUMERAL.match(clave):
            raise ErrorValidacion("numeral_en_palabras")
        if _ROMANO.match(palabra):  # «XII» (también el que sale de normalizar «Ⅻ»)
            raise ErrorValidacion("numeral_en_palabras")
    return texto


def renderizar(plantilla: str, valores: Mapping[str, str]) -> str:
    """Sustituye cada marcador por su valor y escapa el HTML del resultado completo."""
    def sustituir(m: re.Match) -> str:
        return valores[m.group(1)]

    return html.escape(MARCADOR.sub(sustituir, plantilla), quote=True)


def marcadores(plantilla: str) -> set[str]:
    return {m.group(1) for m in MARCADOR.finditer(plantilla)}


# -- coherencia con los hechos ------------------------------------------------------------------
# Verbos de cambio en forma narrativa (no infinitivos: «conviene bajar» es un consejo, no un hecho).
SUBE = frozenset({
    "sube", "suben", "subió", "subieron", "aumenta", "aumentan", "aumentó", "aumentaron", "crece",
    "crecen", "creció", "crecieron", "incrementa", "incrementó", "incrementaron", "elevó",
    "elevaron", "disparó", "dispararon", "ascendió", "ascendieron"})
BAJA = frozenset({
    "baja", "bajan", "bajó", "bajaron", "disminuye", "disminuyen", "disminuyó", "disminuyeron",
    "cae", "caen", "cayó", "cayeron", "redujo", "redujeron", "reduce", "reducen", "descendió",
    "descendieron", "decreció", "decrecieron", "recortó", "recortaron"})
_CLAUSULAS = re.compile(r"[.;:!?]|,| y | pero | mientras | aunque | sino ", re.IGNORECASE)


def _verbos(clausula: str) -> tuple[bool, bool]:
    palabras = {p.lower() for p in _PALABRA.findall(clausula)}
    return bool(palabras & SUBE), bool(palabras & BAJA)


def validar_coherencia(plantilla: str, esperados: Iterable[tuple[tuple[str, ...], tuple[str, ...], str]]
                       ) -> None:
    """Rechaza una plantilla cuyo verbo de cambio contradice el hecho de su sujeto.

    `esperados`: `(prefijos de marcador, raíces de palabra, tendencia)`. Una cláusula pertenece a un
    sujeto si cita un marcador con ese prefijo o una palabra con esa raíz. Con «sube» no puede haber
    verbos de baja, con «baja» no puede haber verbos de subida, y con «estable», «nueva» o
    «sin_comparacion» no puede haber ninguno."""
    esperados = list(esperados)
    for clausula in _CLAUSULAS.split(plantilla):
        sube, baja = _verbos(MARCADOR.sub(" ", clausula))
        if not (sube or baja):
            continue
        usados = marcadores(clausula)
        palabras = [p.lower() for p in _PALABRA.findall(MARCADOR.sub(" ", clausula))]
        for prefijos, raices, tendencia in esperados:
            es_sujeto = any(u.startswith(prefijos) for u in usados) or \
                any(p.startswith(raices) for p in palabras)
            if not es_sujeto:
                continue
            if (tendencia == "sube" and baja) or (tendencia == "baja" and sube) or \
                    (tendencia not in ("sube", "baja") and (sube or baja)):
                raise ErrorValidacion("incoherente_con_los_hechos")
