"""Saneador de textos antes de enviarlos a la IA (arquitectura §9, Minimización).

`sanear` es la ÚNICA fuente del texto que sale hacia el proveedor: la previa muestra su resultado y
el envío usa exactamente el mismo. Quita correos, URL, secuencias de 4+ dígitos (también separadas
por espacios, guiones o puntos), tokens con 4+ dígitos y las `palabras_ocultar` del usuario (sin
distinguir mayúsculas ni acentos). Limita a 80 caracteres. Devuelve `None` (no se envía) si el texto
parece un pago entre personas o si no queda nada útil.
"""

import re
import unicodedata

MAX_CARACTERES = 80

_CORREO = re.compile(r"[\w.+-]+\s*@\s*[\w-]+(?:\.[\w-]+)+")
_TLD = (
    "com|co|net|org|io|app|me|info|biz|edu|gov|ly|tv|dev|shop|store|online|site|xyz|us|es|mx|"
    "ar|cl|pe|ec|br|uk|ai|cc"
)
_URL = re.compile(
    rf"(?:https?://|www\.)\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:{_TLD})(?:/\S*)?(?![\w-])",
    re.IGNORECASE,
)
# 4+ dígitos separados por cualquier puntuación o espacio («1, 2, 3, 4»). Los separadores no
# incluyen dígitos, así que el reintento es lineal por posición (entrada acotada a 300 caracteres).
_SECUENCIA = re.compile(r"\d(?:[\W_]*\d){3,}")
_ESPACIOS = re.compile(r"\s+")
_BORDES = re.compile(r"^[\W_]+|[\W_]+$")
_PALABRA = re.compile(r"[^\W\d_]{3,}")

# Textos típicos de pagos entre personas (Colombia): contienen nombres de terceros. No se envían.
_PAGO_ENTRE_PERSONAS = re.compile(
    r"\bTRANSF(?:ERENCIA|ER)?\b|\bTRANSFERENCIAS?\b|\bNEQUI\b|\bDAVIPLATA\b|\bBRE-?B\b|\bLLAVE\b"
    r"|\bPAGO\s+A\b|\bENVIO\s+A\b|\bGIRO\s+A\b|\bABONO\s+DE\b|\bPAGO\s+DE\s+PERSONA\b|\bP2P\b"
    r"|\bA\s+TERCEROS\b|\bENVIO\s+DE\s+DINERO\b"
)


# Homógrafos triviales (cirílico y griego que se ven como latinos), tras NFKC.
_HOMOGRAFOS = str.maketrans({
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C",
    "Т": "T", "Х": "X", "У": "Y", "І": "I", "Ј": "J", "Ѕ": "S",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N",
    "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
})


def _limpiar(texto: str) -> str:
    """NFKC, sin caracteres de formato (ancho cero, bidi, guion blando) ni de control."""
    t = unicodedata.normalize("NFKC", texto or "")
    return "".join(c if c.isspace() or unicodedata.category(c) not in ("Cf", "Cc") else "" for c in t)


def _plegar_caracter(c: str) -> str:
    base = unicodedata.normalize("NFKD", c.upper()).translate(_HOMOGRAFOS)
    return "".join(x for x in base if not unicodedata.combining(x))


def plegar(texto: str) -> str:
    return "".join(_plegar_caracter(c) for c in texto)


def _compacto(texto: str) -> tuple[str, list[int]]:
    """Solo letras y dígitos plegados; `marcas[i]` = índice original de cada carácter conservado."""
    letras, marcas = [], []
    for i, c in enumerate(texto):
        for f in _plegar_caracter(c):
            if f.isalnum():
                letras.append(f)
                marcas.append(i)
    return "".join(letras), marcas


def clave_oculta(palabra: str) -> str:
    """Forma normalizada (solo letras y dígitos plegados) con la que se busca una palabra oculta."""
    return _compacto(_limpiar(palabra))[0]


def _ocultar_palabras(texto: str, palabras: list[str]) -> str:
    """Borra cada palabra oculta sin distinguir mayúsculas, acentos, puntuación ni espacios
    intermedios («P.E.D.R.O», «p e d r o»). Puede ocultar de más (cruza palabras); nunca de menos.
    No detecta iniciales («J. PEREZ») ni variantes fonéticas."""
    compacto, marcas = _compacto(texto)
    borrar: set[int] = set()
    for palabra in palabras:
        clave = clave_oculta(palabra)
        if len(clave) < 2:
            continue
        inicio = compacto.find(clave)
        while inicio != -1:
            borrar.update(range(marcas[inicio], marcas[inicio + len(clave) - 1] + 1))
            inicio = compacto.find(clave, inicio + 1)
    return "".join(" " if i in borrar else c for i, c in enumerate(texto))


def contiene_dato_sensible(texto: str, palabras_ocultar: list[str] | None = None) -> bool:
    """Para nombres de categoría: una palabra oculta, correo, URL o 4+ dígitos la excluye."""
    t = _limpiar(texto)
    return (_ocultar_palabras(t, palabras_ocultar or []) != t or bool(_CORREO.search(t))
            or bool(_URL.search(t)) or bool(_SECUENCIA.search(t)))


def sanear(descripcion: str, palabras_ocultar: list[str] | None = None) -> str | None:
    texto = _limpiar(descripcion)
    if _PAGO_ENTRE_PERSONAS.search(plegar(texto)):
        return None
    texto = _ocultar_palabras(texto, palabras_ocultar or [])
    texto = _CORREO.sub(" ", texto)
    texto = _URL.sub(" ", texto)
    texto = _SECUENCIA.sub(" ", texto)
    tokens = [t for t in texto.split() if sum(ch.isdigit() for ch in t) < 4]
    texto = _BORDES.sub("", _ESPACIOS.sub(" ", " ".join(tokens)).strip()).upper()
    texto = texto[:MAX_CARACTERES].rstrip()
    texto = _BORDES.sub("", texto)
    return texto if _PALABRA.search(texto) else None
