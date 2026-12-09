"""Frontera de «estable» en el resumen: el porcentaje llega redondeado a un decimal desde SQL."""

import pytest

from app.modulos.resumenes.hechos import _tendencia


@pytest.mark.parametrize("dif,pct,esperado", [
    ("1960.00", "1.9", "estable"),   # 1,94 % redondeado a 1,9
    ("1960.00", "2.0", "sube"),      # 1,96 % redondeado a 2,0: ya no es estable
    ("-1940.00", "-1.9", "estable"),
    ("-1960.00", "-2.0", "baja"),
    ("0.00", None, "estable"),
    ("500.00", None, "sube"),        # sin porcentaje (base 0): manda el signo de la diferencia
    ("-500.00", None, "baja"),
    (None, None, "sin_comparacion"),
])
def test_frontera_de_estable(dif, pct, esperado):
    assert _tendencia(dif, pct) == esperado
