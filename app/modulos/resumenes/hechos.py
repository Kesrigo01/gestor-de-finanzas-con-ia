"""Cifras, hechos cualitativos y plantillas del resumen mensual (arquitectura §7).

`datos` sale del dashboard (SQL, `numeric`) y se guarda como JSON con los importes como cadenas
decimales. Los textos se redactan SOLO con marcadores: la IA no ve importes, y estos se
sustituyen aquí desde `datos`. Todo lo de este módulo es determinista y no usa la IA.
"""

import hashlib
import json
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.formato import cop, mes_es, porcentaje
from app.modulos.tablero import servicio as tablero

MAX_CATEGORIAS = 3
UMBRAL_ESTABLE_PCT = Decimal("2")  # variación menor que esto se dice «estable»
OBLIGATORIOS = ("ingreso_total", "gasto_total", "balance")


def _s(v: Decimal | None) -> str | None:
    return None if v is None else format(v, "f")


def _variacion(v: dict) -> dict:
    return {"anterior": _s(v["anterior"]), "diferencia": _s(v["diferencia"]),
            "porcentaje": _s(v["porcentaje"])}


def calcular_datos(sesion: Session, usuario_id: UUID, mes: date) -> dict:
    d = tablero.dashboard(sesion, usuario_id, mes)
    c = d["comparacion"]
    comparable = c["anterior_tiene_datos"]
    categorias = [
        {"nombre": x["nombre"], "gasto": _s(x["gasto"]), "anterior": _s(x["anterior"]),
         "diferencia": _s(x["diferencia"]) if comparable else None,
         "porcentaje": _s(x["porcentaje"]) if comparable else None}
        for x in d["categorias"] if x["gasto"] > 0][:MAX_CATEGORIAS]
    return {
        "mes": d["mes"], "parcial": d["parcial"], "tiene_datos": d["tiene_datos"],
        "mes_anterior": c["mes_anterior"], "anterior_tiene_datos": comparable,
        "ingreso": _s(d["ingreso"]), "gasto": _s(d["gasto"]), "balance": _s(d["balance"]),
        "comparacion": {k: _variacion(c[k]) for k in ("ingreso", "gasto", "balance")},
        "categorias": categorias,
    }


def hash_datos(datos: dict) -> str:
    return hashlib.sha256(json.dumps(datos, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _tendencia(dif: str | None, pct: str | None) -> str:
    if dif is None:
        return "sin_comparacion"
    d = Decimal(dif)
    if d == 0 or (pct is not None and abs(Decimal(pct)) < UMBRAL_ESTABLE_PCT):
        return "estable"
    return "sube" if d > 0 else "baja"


def _mes_fecha(mes: str) -> date:
    return date(int(mes[:4]), int(mes[5:7]), 1)


def valores(datos: dict) -> dict[str, str]:
    """Marcador -> valor ya formateado. Solo hay marcador si hay valor que mostrar."""
    v = {
        "mes": mes_es(_mes_fecha(datos["mes"])), "mes_anterior": mes_es(_mes_fecha(datos["mes_anterior"])),
        "ingreso_total": cop(datos["ingreso"]), "gasto_total": cop(datos["gasto"]),
        "balance": cop(datos["balance"]),
    }
    for campo in ("ingreso", "gasto"):
        var = datos["comparacion"][campo]
        if var["diferencia"] is not None:
            v[f"{campo}_dif"] = cop(abs(Decimal(var["diferencia"])))
        if var["porcentaje"] is not None:
            v[f"{campo}_pct"] = porcentaje(abs(Decimal(var["porcentaje"])))
    for i, c in enumerate(datos["categorias"], 1):
        v[f"cat_{i}_nombre"], v[f"cat_{i}_total"] = c["nombre"], cop(c["gasto"])
        if c["diferencia"] is not None:
            v[f"cat_{i}_dif"] = cop(abs(Decimal(c["diferencia"])))
        if c["porcentaje"] is not None:
            v[f"cat_{i}_pct"] = porcentaje(abs(Decimal(c["porcentaje"])))
    return v


def hechos(datos: dict) -> dict:
    """Solo cualitativo: sin importes, nombres, fechas ni porcentajes."""
    comp = datos["comparacion"]
    saldo = Decimal(datos["balance"])
    return {
        "mes_en_curso": datos["parcial"],
        "comparacion_disponible": datos["anterior_tiene_datos"],
        "ingreso": _tendencia(comp["ingreso"]["diferencia"], comp["ingreso"]["porcentaje"]),
        "gasto": _tendencia(comp["gasto"]["diferencia"], comp["gasto"]["porcentaje"]),
        "balance": "positivo" if saldo > 0 else "negativo" if saldo < 0 else "cero",
        "categorias": [{"marcador": f"cat_{i}", "tendencia": _tendencia(c["diferencia"], c["porcentaje"])
                        if datos["anterior_tiene_datos"] and Decimal(c["anterior"]) > 0 else
                        ("nueva" if datos["anterior_tiene_datos"] else "sin_comparacion")}
                       for i, c in enumerate(datos["categorias"], 1)],
    }


def entrada_ia(datos: dict) -> dict:
    marcadores = sorted(valores(datos))
    return {"hechos": hechos(datos), "marcadores_permitidos": marcadores,
            "marcadores_obligatorios": list(OBLIGATORIOS)}


_VERBOS = {"sube": "subió", "baja": "bajó"}


def plantilla_local(datos: dict) -> str:
    """Texto sin IA: mismas cifras, solo marcadores (pasa el mismo validador que la IA)."""
    h, v = hechos(datos), valores(datos)
    inicio = "Hasta ahora en" if datos["parcial"] else "En"
    partes = [f"{inicio} {{{{mes}}}} su ingreso fue de {{{{ingreso_total}}}} y su gasto de "
              "{{gasto_total}}, con un balance de {{balance}}."]
    if not h["comparacion_disponible"]:
        partes.append("No hay movimientos de {{mes_anterior}} para comparar.")
    elif h["gasto"] == "estable":
        partes.append("El gasto se mantuvo estable frente a {{mes_anterior}}.")
    else:
        pct = " ({{gasto_pct}})" if "gasto_pct" in v else ""
        parcial = " completo" if datos["parcial"] else ""
        partes.append(f"El gasto {_VERBOS[h['gasto']]} {{{{gasto_dif}}}}{pct} frente a "
                      f"{{{{mes_anterior}}}}{parcial}.")
    n = len(datos["categorias"])
    if n:
        items = [f"{{{{cat_{i}_nombre}}}} ({{{{cat_{i}_total}}}})" for i in range(1, n + 1)]
        lista = items[0] if n == 1 else ", ".join(items[:-1]) + " y " + items[-1]
        partes.append(("La categoría con más gasto fue " if n == 1 else
                       "Las categorías con más gasto fueron ") + lista + ".")
    if datos["parcial"]:
        partes.append("El mes sigue en curso, así que las cifras son parciales.")
    return " ".join(partes)



def esperados(datos: dict) -> list[tuple[tuple[str, ...], tuple[str, ...], str]]:
    """Qué verbos de cambio admite cada sujeto del texto (ver `plantillas.validar_coherencia`)."""
    h = hechos(datos)
    return [(("gasto_",), ("gast",), h["gasto"]), (("ingreso_",), ("ingres",), h["ingreso"]),
            *[((f"{c['marcador']}_",), (), c["tendencia"]) for c in h["categorias"]]]
