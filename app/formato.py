"""Formato es-CO de cifras que ya vienen calculadas (nunca se calcula aquí: solo se escribe)."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

NBSP = " "
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")


def _numero(valor: Decimal, decimales: int) -> str:
    cuantizado = valor.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    entero, _, frac = format(abs(cuantizado), "f").partition(".")
    grupos = f"{int(entero):,}".replace(",", ".")
    return grupos + ("," + frac if decimales else "")


def cop(valor: Decimal | str) -> str:
    """«$ 1.234.567» (sin decimales si son «.00»), «$ 1.234,50», «-$ 300»."""
    d = Decimal(valor)
    texto = _numero(d, 0 if d == d.to_integral_value() else 2)
    return f"-${NBSP}{texto}" if d < 0 else f"${NBSP}{texto}"


def porcentaje(valor: Decimal | str, decimales: int = 1) -> str:
    return f"{_numero(Decimal(valor), decimales)}{NBSP}%"


def mes_es(mes: date) -> str:
    return f"{MESES[mes.month - 1]} de {mes.year}"


def sumar_meses(mes: date, n: int) -> date:
    total = mes.year * 12 + mes.month - 1 + n
    return date(total // 12, total % 12 + 1, 1)
