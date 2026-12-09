"""Carga y valida `umbrales.toml` (arquitectura §7). Un archivo inválido impide arrancar el módulo."""

import tomllib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

ARCHIVO = Path(__file__).resolve().parent / "umbrales.toml"


@dataclass(frozen=True)
class Exceso:
    razon_pct: Decimal
    diferencia_min: Decimal
    meses_base: int


@dataclass(frozen=True)
class Suscripcion:
    min_cargos: int
    dias_min: int
    dias_max: int
    tolerancia_pct: Decimal
    ventana_meses: int


@dataclass(frozen=True)
class Subida:
    min_cargos_previos: int
    subida_pct: Decimal


@dataclass(frozen=True)
class Umbrales:
    numerales: frozenset[str]
    max_consejos: int
    max_llamadas_ia: int
    exceso: Exceso
    suscripcion: Suscripcion
    subida: Subida


def _dec(v: object, nombre: str, minimo: Decimal = Decimal(0)) -> Decimal:
    try:
        d = Decimal(str(v))
    except InvalidOperation as e:
        raise ValueError(f"umbral inválido: {nombre}") from e
    if not d.is_finite() or d < minimo:
        raise ValueError(f"umbral fuera de rango: {nombre}")
    return d


def _ent(v: object, nombre: str, minimo: int = 1, maximo: int = 1000) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not minimo <= v <= maximo:
        raise ValueError(f"umbral fuera de rango: {nombre}")
    return v


def cargar(ruta: Path | str | None = None) -> Umbrales:
    with open(ruta or ARCHIVO, "rb") as f:
        t = tomllib.load(f)
    try:
        c, e, s, u = t["consejos"], t["consejos"]["exceso_categoria"], t["consejos"]["suscripcion"], \
            t["consejos"]["subida_recurrente"]
        numerales = frozenset(str(x).strip().lower() for x in t["texto"]["numerales"])
    except (KeyError, TypeError) as ex:
        raise ValueError(f"umbrales.toml incompleto: falta {ex}") from ex
    dmin, dmax = _ent(s["dias_min"], "dias_min"), _ent(s["dias_max"], "dias_max")
    if dmin > dmax:
        raise ValueError("dias_min no puede superar dias_max")
    return Umbrales(
        numerales=numerales,
        max_consejos=_ent(c["max_consejos"], "max_consejos", 1, 100),
        max_llamadas_ia=_ent(c["max_llamadas_ia"], "max_llamadas_ia", 0, 100),
        exceso=Exceso(_dec(e["razon_pct"], "razon_pct", Decimal(1)),
                      _dec(e["diferencia_min"], "diferencia_min"),
                      _ent(e["meses_base"], "meses_base", 1, 12)),
        suscripcion=Suscripcion(_ent(s["min_cargos"], "min_cargos", 2, 24), dmin, dmax,
                                _dec(s["tolerancia_pct"], "tolerancia_pct"),
                                _ent(s["ventana_meses"], "ventana_meses", 1, 24)),
        subida=Subida(_ent(u["min_cargos_previos"], "min_cargos_previos", 2, 24),
                      _dec(u["subida_pct"], "subida_pct", Decimal(0))),
    )


@lru_cache
def umbrales_por_defecto() -> Umbrales:
    return cargar()
