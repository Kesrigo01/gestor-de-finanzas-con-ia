"""Predicción del gasto del mes siguiente, total y por categoría (arquitectura §8). No usa IA.

Las cifras salen de `metodos` (Decimal puro); aquí solo se consulta, se guarda y se da forma a la
respuesta. El mes objetivo se regenera mientras no empiece; después queda congelado para comparar
lo real con lo previsto. Todo filtra por `usuario_id`; transferencias y anuladas no cuentan.
"""

import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.comun import fecha_a_mes
from app.errores import ErrorApi
from app.formato import sumar_meses
from app.modelos import Categoria, Prediccion
from app.modulos.prediccion import metodos as M
from app.modulos.tablero import servicio as tablero
from app.umbrales import Umbrales

VERSION = 1  # cambia si cambia el algoritmo: invalida el `datos_hash` de lo guardado
SIN_CATEGORIA = "Sin categoría"

_MESES = text("""
SELECT CAST(date_trunc('month', fecha) AS date) AS mes, max(fecha) AS ultima
FROM transacciones
WHERE usuario_id = :u AND anulada_en IS NULL AND tipo IN ('gasto', 'ingreso') AND fecha < :actual
GROUP BY 1 ORDER BY 1 DESC LIMIT :max
""")
_GASTO = text("""
SELECT CAST(date_trunc('month', fecha) AS date) AS mes, CAST(categoria_id AS text) AS categoria,
       -sum(importe) AS gasto
FROM transacciones
WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
  AND fecha >= :desde AND fecha < :actual
GROUP BY 1, 2
""")
_CARGOS = text("""
SELECT comercio_normalizado AS comercio, fecha, -importe AS importe,
       CAST(categoria_id AS text) AS categoria
FROM transacciones
WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL AND importe < 0
  AND comercio_normalizado <> '' AND fecha >= :desde AND fecha < :actual
ORDER BY comercio_normalizado, fecha, id
""")


def siguiente_mes() -> date:
    return sumar_meses(tablero.mes_actual(), 1)


def cargar(s: Session, usuario_id: UUID) -> tuple[M.Datos, list[dict]]:
    """Historia: los últimos (hasta 24) meses completos con movimientos y sus avisos."""
    actual = tablero.mes_actual()
    filas = s.execute(_MESES, {"u": usuario_id, "actual": actual, "max": M.MAX_MESES}).mappings().all()
    if not filas:
        return M.Datos([], {}), M.advertencias([], sumar_meses(actual, -1), None)
    meses = [f["mes"] for f in reversed(filas)]
    ultima = filas[0]["ultima"]
    p = {"u": usuario_id, "desde": meses[0], "actual": actual}
    indice = {m: i for i, m in enumerate(meses)}
    gasto: dict[str | None, list[Decimal]] = defaultdict(lambda: [Decimal(0)] * len(meses))
    for f in s.execute(_GASTO, p).mappings():
        if f["mes"] in indice:  # un mes sin gasto ni ingreso (solo transferencias) no es historia
            gasto[f["categoria"]][indice[f["mes"]]] += f["gasto"]
    cargos = [M.Cargo(f["comercio"], f["fecha"], f["importe"], f["categoria"])
              for f in s.execute(_CARGOS, p).mappings() if f["fecha"].replace(day=1) in indice]
    av = M.advertencias(meses, sumar_meses(actual, -1), ultima)
    return M.Datos(meses, dict(gasto), cargos), av


def _hash(mes: date, datos: M.Datos, av: list[dict], u: Umbrales) -> str:
    s = u.suscripcion
    base = {
        "v": VERSION, "mes": fecha_a_mes(mes), "meses": [fecha_a_mes(m) for m in datos.meses],
        "gasto": {c or "": [format(v, "f") for v in serie] for c, serie in sorted(
            datos.gasto.items(), key=lambda kv: kv[0] or "")},
        "cargos": [[c.comercio, c.fecha.isoformat(), format(c.importe, "f"), c.categoria or ""]
                   for c in datos.cargos],
        "avisos": av, "reglas": [s.dias_min, s.dias_max, format(s.tolerancia_pct, "f")],
    }
    return hashlib.sha256(json.dumps(base, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _reglas(u: Umbrales) -> M.Reglas:
    s = u.suscripcion
    return M.Reglas(s.dias_min, s.dias_max, s.tolerancia_pct)


def _fila_db(usuario_id: UUID, mes: date, ambito: str, cat: UUID | None, f: M.Fila, n: int,
             av: list[dict], h: str) -> Prediccion:
    detalle = {"n_errores": f.n_errores, "alfa": format(f.alfa, "f") if f.alfa is not None else None,
               "recurrentes": f.recurrentes,
               "resto": format(f.resto, "f") if f.resto is not None else None}
    return Prediccion(
        usuario_id=usuario_id, mes=mes, ambito=ambito, categoria_id=cat, metodo=f.metodo,
        valor=f.valor, minimo=f.minimo, maximo=f.maximo, meses_historia=n,
        advertencias=av if ambito == "total" else [], mae_modelo=f.mae_modelo, mae_base=f.mae_base,
        datos_hash=h, detalle=detalle)


def generar(s: Session, usuario_id: UUID, mes: date, u: Umbrales) -> dict:
    if mes != siguiente_mes():
        raise ErrorApi(409, "mes_no_permitido", "Solo se puede generar la predicción del mes siguiente")
    # Un solo generador a la vez por usuario; lo leído después del bloqueo ya es lo confirmado.
    s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
              {"k": f"prediccion:{usuario_id}"})
    if mes != siguiente_mes():  # el mes pudo empezar mientras se esperaba el bloqueo
        raise ErrorApi(409, "mes_no_permitido", "Solo se puede generar la predicción del mes siguiente")
    datos, av = cargar(s, usuario_id)
    h = _hash(mes, datos, av, u)
    calculo = M.calcular(datos, _reglas(u))
    filas = [_fila_db(usuario_id, mes, "total", None, calculo.total, calculo.meses_historia, av, h)]
    for cat, f in calculo.categorias.items():
        filas.append(_fila_db(usuario_id, mes, "sin_categoria" if cat is None else "categoria",
                              UUID(cat) if cat else None, f, calculo.meses_historia, av, h))
    s.execute(delete(Prediccion).where(Prediccion.usuario_id == usuario_id, Prediccion.mes == mes))
    s.add_all(filas)
    s.flush()
    return obtener(s, usuario_id, mes, u)


def _nombre(p: Prediccion, nombres: dict[UUID, str]) -> str | None:
    if p.ambito == "sin_categoria":
        return SIN_CATEGORIA
    return nombres.get(p.categoria_id) if p.categoria_id else None


def _fila_out(p: Prediccion, nombres: dict[UUID, str]) -> dict:
    d = p.detalle or {}
    return {
        "ambito": p.ambito, "categoria_id": p.categoria_id,
        "categoria_nombre": _nombre(p, nombres),
        "metodo": p.metodo, "valor": p.valor, "minimo": p.minimo, "maximo": p.maximo,
        "meses_historia": p.meses_historia, "advertencias": p.advertencias or [],
        "mae_modelo": p.mae_modelo, "mae_base": p.mae_base,
        "detalle": {"n_errores": d.get("n_errores", 0), "alfa": d.get("alfa"),
                    "recurrentes": d.get("recurrentes", []), "resto": d.get("resto")},
    }


def obtener(s: Session, usuario_id: UUID, mes: date, u: Umbrales) -> dict:
    filas = list(s.scalars(select(Prediccion).where(
        Prediccion.usuario_id == usuario_id, Prediccion.mes == mes)))
    base = {"mes": fecha_a_mes(mes), "generable": mes == siguiente_mes()}
    if not filas:
        return {**base, "estado": "sin_generar", "generada_en": None, "total": None, "categorias": []}
    if mes <= tablero.mes_actual():
        estado = "congelado"  # el mes ya empezó: lo previsto no se toca
    else:
        datos, av = cargar(s, usuario_id)
        estado = "vigente" if _hash(mes, datos, av, u) == filas[0].datos_hash else "desactualizado"
    nombres = {c.id: c.nombre for c in s.scalars(select(Categoria).where(Categoria.usuario_id == usuario_id))}
    total = next(f for f in filas if f.ambito == "total")
    cats = sorted((f for f in filas if f.ambito != "total"),
                  key=lambda f: (-(f.valor or Decimal(0)), f.ambito == "categoria",
                                 nombres.get(f.categoria_id, ""), str(f.categoria_id)))
    return {**base, "estado": estado, "generada_en": max(f.creado_en for f in filas),
            "total": _fila_out(total, nombres), "categorias": [_fila_out(f, nombres) for f in cats]}
