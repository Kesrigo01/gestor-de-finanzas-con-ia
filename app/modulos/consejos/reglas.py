"""Reglas de consejos de ahorro (arquitectura §7). Funciones puras sobre cifras ya consultadas.

Todo cálculo es `Decimal`; las comparaciones usan los mismos valores (a 2 decimales) que se
guardan en la evidencia, de modo que cada consejo se puede verificar a mano con lo que muestra.
La evidencia lleva periodo, valores, fórmula, umbral e IDs de las transacciones que lo sustentan.
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from app.formato import cop, mes_es, porcentaje, sumar_meses
from app.umbrales import Umbrales

REGLAS = ("presupuesto_superado", "exceso_categoria", "subida_recurrente", "suscripcion")
CENT = Decimal("0.01")
UNO = Decimal("0.1")
MAX_IDS = 50  # IDs de transacciones por consejo (las de mayor importe primero)


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def q1(x: Decimal) -> Decimal:
    return x.quantize(UNO, rounding=ROUND_HALF_UP)


def _s(x: Decimal) -> str:
    return format(x, "f")


def _nombre_mes(mes: str) -> str:
    return mes_es(date(int(mes[:4]), int(mes[5:7]), 1))


def mes_txt(mes: date) -> str:
    return f"{mes.year:04d}-{mes.month:02d}"


@dataclass(frozen=True)
class Hallazgo:
    regla: str
    clave: str
    evidencia: dict
    orden: Decimal = field(default=Decimal(0), compare=False)  # mayor primero dentro de la regla


@dataclass(frozen=True)
class Cargo:
    id: str
    fecha: date
    importe: Decimal  # positivo: dinero que salió


def hash_evidencia(evidencia: dict) -> str:
    """Hash de lo que sustenta el consejo. Los nombres (presentación) no cuentan: renombrar una
    categoría no hace reaparecer un consejo descartado."""
    base = {k: v for k, v in evidencia.items() if k not in ("categoria_nombre", "comercio")}
    return hashlib.sha256(json.dumps(base, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _valor(clave: str, etiqueta: str, valor: str, tipo: str) -> dict:
    if tipo == "dinero":
        valor = _s(q2(Decimal(valor)))
    return {"clave": clave, "etiqueta": etiqueta, "valor": valor, "tipo": tipo}


# -- exceso por categoría ---------------------------------------------------------------------
def evaluar_exceso(mes: date, gasto_mes: dict[str, Decimal], base: list[tuple[date, dict[str, Decimal]]],
                   nombres: dict[str, str], ids: dict[str, list[str]], totales: dict[str, int],
                   u: Umbrales) -> list[Hallazgo]:
    """`base`: los meses previos CON datos (se exigen `meses_base`). El promedio cuenta como cero
    el mes en que la categoría no tuvo gasto. Sin promedio positivo no hay «exceso» que medir."""
    e = u.exceso
    if len(base) != e.meses_base:
        return []
    res = []
    for cat, gasto in gasto_mes.items():
        promedio = q2(sum((b.get(cat, Decimal(0)) for _, b in base), Decimal(0)) / len(base))
        dif = gasto - promedio
        if promedio <= 0 or gasto * 100 < promedio * e.razon_pct or dif < e.diferencia_min:
            continue
        razon = q1(gasto * 100 / promedio)
        ev = {
            "periodo": mes_txt(mes), "periodo_base": [mes_txt(m) for m, _ in base],
            "categoria_id": cat, "categoria_nombre": nombres.get(cat, "Categoría"),
            "valores": [
                _valor("gasto", "Gasto del mes", _s(gasto), "dinero"),
                _valor("promedio", f"Promedio de los {e.meses_base} meses previos", _s(promedio), "dinero"),
                _valor("diferencia", "Diferencia con el promedio", _s(dif), "dinero"),
                _valor("razon_pct", "Gasto sobre el promedio", _s(razon), "porcentaje"),
            ],
            "detalle": [_valor(f"base_{i}", f"Gasto en {mes_es(m)}", _s(b.get(cat, Decimal(0))), "dinero")
                        for i, (m, b) in enumerate(base, 1)],
            "formula": (f"gasto del mes >= {_s(e.razon_pct.normalize())} % del promedio de los "
                        f"{e.meses_base} meses previos y gasto - promedio >= {cop(e.diferencia_min)}"),
            "umbral": f"{_s(e.razon_pct.normalize())} % del promedio y {cop(e.diferencia_min)} de diferencia",
            "parametros": {"razon_pct": _s(e.razon_pct.normalize()),
                           "diferencia_min": _s(e.diferencia_min), "meses_base": e.meses_base},
            "transacciones": ids.get(cat, [])[:MAX_IDS], "transacciones_total": totales.get(cat, 0),
        }
        res.append(Hallazgo("exceso_categoria", cat, ev, dif))
    return res


# -- presupuesto superado ---------------------------------------------------------------------
def evaluar_presupuesto(mes: date, lineas: list[dict], ids: dict[str, list[str]],
                        totales: dict[str, int]) -> list[Hallazgo]:
    """`lineas`: `{categoria_id, nombre, presupuesto, gastado}`. Presupuesto 0 = «sin tope»."""
    res = []
    for ln in lineas:
        p, g, cat = ln["presupuesto"], ln["gastado"], ln["categoria_id"]
        if p <= 0 or g <= p:
            continue
        ev = {
            "periodo": mes_txt(mes), "categoria_id": cat, "categoria_nombre": ln["nombre"],
            "valores": [
                _valor("gasto", "Gasto del mes", _s(g), "dinero"),
                _valor("presupuesto", "Presupuesto del mes", _s(p), "dinero"),
                _valor("exceso", "Exceso sobre el presupuesto", _s(g - p), "dinero"),
                _valor("uso_pct", "Presupuesto usado", _s(q1(g * 100 / p)), "porcentaje"),
            ],
            "detalle": [],
            "formula": "gasto del mes > presupuesto de la categoría",
            "umbral": "cualquier gasto por encima del presupuesto (presupuesto mayor que cero)",
            "parametros": {},
            "transacciones": ids.get(cat, [])[:MAX_IDS], "transacciones_total": totales.get(cat, 0),
        }
        res.append(Hallazgo("presupuesto_superado", cat, ev, g - p))
    return res


# -- cargos recurrentes -----------------------------------------------------------------------
def _mediana(cargos: list[Cargo]) -> Decimal:
    return q2(Decimal(median(c.importe for c in cargos)))


def _estable(cargos: list[Cargo], med: Decimal, tol: Decimal) -> bool:
    return med > 0 and all(abs(c.importe - med) * 100 <= med * tol for c in cargos)


def _cadena(cargos: list[Cargo], fin: int, dmin: int, dmax: int) -> list[Cargo]:
    """Cargos consecutivos, separados dmin–dmax días, que terminan en `cargos[fin]`."""
    i = fin
    while i > 0 and dmin <= (cargos[i].fecha - cargos[i - 1].fecha).days <= dmax:
        i -= 1
    return cargos[i:fin + 1]


def _mayor_estable(cargos: list[Cargo], minimo: int, tol: Decimal) -> tuple[list[Cargo], Decimal] | None:
    """El tramo final más largo (≥ `minimo` cargos) cuyos importes están a ±tol de su mediana."""
    for k in range(len(cargos), minimo - 1, -1):
        tramo = cargos[-k:]
        med = _mediana(tramo)
        if _estable(tramo, med, tol):
            return tramo, med
    return None


def recurrente_final(cargos: list[Cargo], n: int, dias_min: int, dias_max: int, tolerancia: Decimal
                     ) -> tuple[list[Cargo], Decimal] | None:
    """Recurrencia vigente de un comercio (la usa la predicción, §8): sus últimos `n` cargos están
    separados `dias_min`–`dias_max` días y cada uno a ±`tolerancia` % de su mediana. Devuelve esos
    cargos y la mediana, o `None`. Misma lógica de cadena y estabilidad que `suscripcion`."""
    cargos = sorted(cargos, key=lambda c: (c.fecha, c.id))
    if len(cargos) < n:
        return None
    tramo = _cadena(cargos, len(cargos) - 1, dias_min, dias_max)[-n:]
    if len(tramo) < n:
        return None
    med = _mediana(tramo)
    return (tramo, med) if _estable(tramo, med, tolerancia) else None


def _detalle_cargos(cargos: list[Cargo]) -> list[dict]:
    return [{"id": c.id, "fecha": c.fecha.isoformat(), "importe": _s(c.importe)} for c in cargos]


def evaluar_recurrentes(mes: date, cargos_por_comercio: dict[str, list[Cargo]], u: Umbrales
                        ) -> list[Hallazgo]:
    """`suscripcion` y `subida_recurrente` por comercio. El cargo más reciente debe caer en `mes`.
    Si el último cargo sube sobre la mediana de los previos estables, solo hay subida."""
    s, b = u.suscripcion, u.subida
    siguiente = sumar_meses(mes, 1)
    res = []
    for comercio, cargos in cargos_por_comercio.items():
        cargos = sorted(cargos, key=lambda c: (c.fecha, c.id))
        en_mes = [i for i, c in enumerate(cargos) if mes <= c.fecha < siguiente]
        if not en_mes:
            continue
        cadena = _cadena(cargos, en_mes[-1], s.dias_min, s.dias_max)
        ultimo, previos = cadena[-1], cadena[:-1]
        estable = _mayor_estable(previos, b.min_cargos_previos, s.tolerancia_pct) \
            if len(previos) >= b.min_cargos_previos else None
        if estable and ultimo.importe * 100 >= estable[1] * (100 + b.subida_pct):
            tramo, med = estable
            aumento = q1((ultimo.importe - med) * 100 / med)
            ev = _evidencia_recurrente(
                mes, comercio, tramo + [ultimo], [
                    _valor("mediana", "Mediana de los cargos previos", _s(med), "dinero"),
                    _valor("ultimo", "Último cargo", _s(ultimo.importe), "dinero"),
                    _valor("aumento_pct", "Aumento sobre la mediana", _s(aumento), "porcentaje"),
                    _valor("n_previos", "Cargos previos comparados", str(len(tramo)), "entero")],
                f"último cargo >= {_s(b.subida_pct.normalize())} % sobre la mediana de "
                f"{b.min_cargos_previos} o más cargos previos estables, separados "
                f"{s.dias_min}-{s.dias_max} días (cada uno a ±{_s(s.tolerancia_pct.normalize())} % "
                "de su mediana)",
                {"subida_pct": _s(b.subida_pct.normalize()), "min_cargos_previos": b.min_cargos_previos,
                 "dias_min": s.dias_min, "dias_max": s.dias_max,
                 "tolerancia_pct": _s(s.tolerancia_pct.normalize())})
            res.append(Hallazgo("subida_recurrente", comercio, ev, aumento))
            continue
        tramo_med = _mayor_estable(cadena, s.min_cargos, s.tolerancia_pct)
        if tramo_med:
            tramo, med = tramo_med
            desv = q1(max(abs(c.importe - med) * 100 / med for c in tramo))
            ev = _evidencia_recurrente(
                mes, comercio, tramo, [
                    _valor("n_cargos", "Cargos seguidos", str(len(tramo)), "entero"),
                    _valor("mediana", "Mediana de los cargos", _s(med), "dinero"),
                    _valor("desviacion_pct", "Mayor desviación respecto a la mediana", _s(desv),
                           "porcentaje")],
                f">= {s.min_cargos} cargos del comercio separados {s.dias_min}-{s.dias_max} días, cada uno a "
                f"±{_s(s.tolerancia_pct.normalize())} % de la mediana",
                {"min_cargos": s.min_cargos, "dias_min": s.dias_min, "dias_max": s.dias_max,
                 "tolerancia_pct": _s(s.tolerancia_pct.normalize())})
            res.append(Hallazgo("suscripcion", comercio, ev, med))
    return res


def _evidencia_recurrente(mes: date, comercio: str, cargos: list[Cargo], valores: list[dict],
                          formula: str, parametros: dict) -> dict:
    return {
        "periodo": mes_txt(mes), "comercio": comercio.title(), "comercio_clave": comercio,
        "valores": valores,
        "detalle": [_valor(f"cargo_{i}", f"Cargo del {c.fecha.isoformat()}", _s(c.importe), "dinero")
                    for i, c in enumerate(cargos, 1)],
        "intervalos_dias": [(b.fecha - a.fecha).days for a, b in zip(cargos, cargos[1:], strict=False)],
        "formula": formula, "umbral": formula, "parametros": parametros,
        "cargos": _detalle_cargos(cargos),
        "transacciones": [c.id for c in cargos], "transacciones_total": len(cargos),
    }


# -- textos -----------------------------------------------------------------------------------
_FORMATO = {"dinero": cop, "porcentaje": porcentaje, "entero": str}

PLANTILLAS_LOCALES = {
    "exceso_categoria": (
        "Su gasto en {{categoria}} durante {{mes}} fue de {{gasto}}, {{diferencia}} por encima del "
        "promedio de los meses anteriores ({{promedio}}). Revise si fue un gasto puntual o si "
        "conviene ponerle un tope a esta categoría."),
    "presupuesto_superado": (
        "En {{mes}} gastó {{gasto}} en {{categoria}}, {{exceso}} más que su presupuesto de "
        "{{presupuesto}}. Considere ajustar el presupuesto o recortar gastos en esta categoría el "
        "próximo mes."),
    "suscripcion": (
        "Parece que paga {{comercio}} cada mes: {{n_cargos}} cargos seguidos de cerca de {{mediana}}. "
        "Si ya no lo usa, cancelarlo es un ahorro seguro; si lo usa, revise si existe un plan más "
        "económico."),
    "subida_recurrente": (
        "El último cargo de {{comercio}} fue de {{ultimo}}, un {{aumento_pct}} más que lo habitual "
        "({{mediana}}). Revise si hubo un cambio de plan o de precio y compare alternativas."),
}
OBLIGATORIOS = {
    "exceso_categoria": ("categoria", "gasto"),
    "presupuesto_superado": ("categoria", "gasto", "presupuesto"),
    "suscripcion": ("comercio", "mediana"),
    "subida_recurrente": ("comercio", "ultimo"),
}


def valores_marcadores(evidencia: dict) -> dict[str, str]:
    """Marcador -> valor formateado, solo desde la evidencia guardada (nunca se recalcula)."""
    v = {"mes": _nombre_mes(evidencia["periodo"])}
    if "categoria_nombre" in evidencia:
        v["categoria"] = evidencia["categoria_nombre"]
    if "comercio" in evidencia:
        v["comercio"] = evidencia["comercio"]
    for x in evidencia["valores"]:
        v[x["clave"]] = _FORMATO[x["tipo"]](x["valor"])
    return v


def hechos_cualitativos(regla: str, evidencia: dict) -> dict:
    """Lo único que la IA sabe del hallazgo: una etiqueta de magnitud, nunca la cifra."""
    por = {x["clave"]: Decimal(x["valor"]) for x in evidencia["valores"]}
    if regla == "exceso_categoria":
        return {"intensidad": "alta" if por["razon_pct"] >= 200 else "moderada"}
    if regla == "presupuesto_superado":
        return {"magnitud": "alta" if por["uso_pct"] >= 150 else "leve"}
    if regla == "subida_recurrente":
        return {"magnitud": "alta" if por["aumento_pct"] >= 25 else "moderada"}
    return {"periodicidad": "mensual"}


def esperados(regla: str) -> list[tuple[tuple[str, ...], tuple[str, ...], str]]:
    """Coherencia del texto con el hecho: gasto alto, presupuesto superado o cargo que sube nunca
    «bajan». Una suscripción estable no impone verbos (un consejo puede hablar de ahorrar)."""
    if regla == "suscripcion":
        return []
    return [(("",), ("",), "sube")]
