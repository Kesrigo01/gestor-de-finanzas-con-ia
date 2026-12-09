"""Cifras del dashboard y de los gráficos (arquitectura §3 Convenciones).

Todo se calcula en SQL con `numeric`; Python solo ordena y da forma al JSON. Gasto neto =
`-SUM(importe)` con `tipo='gasto'` (un reembolso es gasto positivo); ingreso = `SUM` con
`tipo='ingreso'`; transferencias y anuladas no cuentan. Un mes sin movimientos no es un mes en cero.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.comun import fecha_a_mes
from app.errores import ErrorApi
from app.modelos import Prediccion

ZONA = ZoneInfo("America/Bogota")
MAX_MESES = 36
CERO = Decimal("0.00")


def hoy() -> date:
    return datetime.now(ZONA).date()


def mes_actual() -> date:
    return hoy().replace(day=1)


def rango_meses(desde: date | None, hasta: date | None) -> tuple[date, date]:
    hasta = hasta or mes_actual()
    if desde is None:
        total = hasta.year * 12 + hasta.month - 1 - 11
        desde = date(total // 12, total % 12 + 1, 1)
    if desde > hasta:
        raise ErrorApi(422, "rango_invalido", "«desde» no puede ser posterior a «hasta»")
    if (hasta.year - desde.year) * 12 + hasta.month - desde.month + 1 > MAX_MESES:
        raise ErrorApi(422, "rango_invalido", f"El rango no puede superar {MAX_MESES} meses")
    return desde, hasta


_SERIE = text("""
WITH meses AS (
  SELECT CAST(g AS date) AS mes
  FROM generate_series(CAST(:desde AS date) - interval '1 month', CAST(:hasta AS date),
                       interval '1 month') AS g
), agg AS (
  SELECT CAST(date_trunc('month', fecha) AS date) AS mes, count(*) AS n,
         COALESCE(sum(importe) FILTER (WHERE tipo = 'ingreso'), 0) AS ingreso,
         COALESCE(-sum(importe) FILTER (WHERE tipo = 'gasto'), 0) AS gasto
  FROM transacciones
  WHERE usuario_id = :u AND anulada_en IS NULL
    AND fecha >= CAST(:desde AS date) - interval '1 month'
    AND fecha < CAST(:hasta AS date) + interval '1 month'
  GROUP BY 1
), m AS (
  SELECT meses.mes, COALESCE(agg.n, 0) AS n, agg.ingreso, agg.gasto,
         agg.ingreso - agg.gasto AS balance
  FROM meses LEFT JOIN agg ON agg.mes = meses.mes
), c AS (
  SELECT m.*, lag(n) OVER w AS n_ant, lag(ingreso) OVER w AS ingreso_ant,
         lag(gasto) OVER w AS gasto_ant, lag(balance) OVER w AS balance_ant
  FROM m WINDOW w AS (ORDER BY mes)
)
SELECT mes, n, ingreso, gasto, balance, n_ant, ingreso_ant, gasto_ant, balance_ant,
  CASE WHEN n_ant > 0 THEN COALESCE(ingreso, 0) - ingreso_ant END AS ingreso_dif,
  CASE WHEN n_ant > 0 AND ingreso_ant > 0
       THEN round((COALESCE(ingreso, 0) - ingreso_ant) * 100 / ingreso_ant, 1) END AS ingreso_pct,
  CASE WHEN n_ant > 0 THEN COALESCE(gasto, 0) - gasto_ant END AS gasto_dif,
  CASE WHEN n_ant > 0 AND gasto_ant > 0
       THEN round((COALESCE(gasto, 0) - gasto_ant) * 100 / gasto_ant, 1) END AS gasto_pct,
  CASE WHEN n_ant > 0 THEN COALESCE(balance, 0) - balance_ant END AS balance_dif,
  CASE WHEN n_ant > 0 AND balance_ant > 0
       THEN round((COALESCE(balance, 0) - balance_ant) * 100 / balance_ant, 1) END AS balance_pct
FROM c WHERE mes >= CAST(:desde AS date) ORDER BY mes
""")

_CATEGORIAS = text("""
WITH g AS (
  SELECT categoria_id, -sum(importe) AS gasto FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= :mes AND fecha < CAST(:mes AS date) + interval '1 month'
  GROUP BY categoria_id
), a AS (
  SELECT categoria_id, -sum(importe) AS gasto FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= CAST(:mes AS date) - interval '1 month' AND fecha < :mes
  GROUP BY categoria_id
)
SELECT g.categoria_id, COALESCE(c.nombre, 'Sin categoría') AS nombre, g.gasto,
       COALESCE(a.gasto, 0) AS anterior, g.gasto - COALESCE(a.gasto, 0) AS diferencia,
       CASE WHEN a.gasto > 0 THEN round((g.gasto - a.gasto) * 100 / a.gasto, 1) END AS porcentaje
FROM g
LEFT JOIN a ON a.categoria_id IS NOT DISTINCT FROM g.categoria_id
LEFT JOIN categorias c ON c.usuario_id = :u AND c.id = g.categoria_id
ORDER BY g.gasto DESC, nombre, g.categoria_id
""")

_PRESUPUESTOS = text("""
WITH g AS (
  SELECT categoria_id, -sum(importe) AS gasto FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= :mes AND fecha < CAST(:mes AS date) + interval '1 month'
  GROUP BY categoria_id
)
SELECT p.categoria_id, c.nombre, p.importe AS presupuesto, COALESCE(g.gasto, 0) AS gastado,
       p.importe - COALESCE(g.gasto, 0) AS restante,
       CASE WHEN p.importe > 0 THEN round(COALESCE(g.gasto, 0) * 100 / p.importe, 1) END
         AS porcentaje_usado,
       (p.importe > 0 AND COALESCE(g.gasto, 0) > p.importe) AS excedido  -- 0 = «sin tope»
FROM presupuestos p
JOIN categorias c ON c.usuario_id = p.usuario_id AND c.id = p.categoria_id
LEFT JOIN g ON g.categoria_id = p.categoria_id
WHERE p.usuario_id = :u AND p.mes = :mes
ORDER BY c.nombre, p.categoria_id
""")


_PRESUPUESTO_TOTAL = text("""
WITH g AS (
  SELECT categoria_id, -sum(importe) AS gasto FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= :mes AND fecha < CAST(:mes AS date) + interval '1 month'
  GROUP BY categoria_id
)
SELECT sum(p.importe) AS presupuesto, sum(COALESCE(g.gasto, 0)) AS gastado,
       sum(p.importe) - sum(COALESCE(g.gasto, 0)) AS restante,
       round(sum(COALESCE(g.gasto, 0)) * 100 / sum(p.importe), 1) AS porcentaje_usado,
       sum(COALESCE(g.gasto, 0)) > sum(p.importe) AS excedido,
       array_agg(c.nombre ORDER BY c.nombre, p.categoria_id) AS categorias
FROM presupuestos p
JOIN categorias c ON c.usuario_id = p.usuario_id AND c.id = p.categoria_id
LEFT JOIN g ON g.categoria_id = p.categoria_id
WHERE p.usuario_id = :u AND p.mes = :mes AND p.importe > 0
HAVING count(*) > 0
""")

# Cuatro mayores gastos netos positivos + «Otras». Participación en décimas por mayor residuo:
# la suma es exactamente 100.0.
_DISTRIBUCION = text("""
WITH g AS (
  SELECT categoria_id, -sum(importe) AS gasto FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= :mes AND fecha < CAST(:mes AS date) + interval '1 month'
  GROUP BY categoria_id
), r AS (
  SELECT g.categoria_id, COALESCE(c.nombre, 'Sin categoría') AS nombre, g.gasto,
         row_number() OVER (ORDER BY g.gasto DESC, COALESCE(c.nombre, 'Sin categoría'),
                            g.categoria_id) AS pos
  FROM g LEFT JOIN categorias c ON c.usuario_id = :u AND c.id = g.categoria_id
  WHERE g.gasto > 0
), p AS (
  SELECT CASE WHEN categoria_id IS NULL THEN 'sin_categoria' ELSE 'categoria' END AS tipo,
         categoria_id, nombre, gasto, pos
  FROM r WHERE pos <= 4
  UNION ALL
  SELECT 'otras', NULL, 'Otras', sum(gasto), 5 FROM r WHERE pos > 4 HAVING count(*) > 0
), t AS (SELECT sum(gasto) AS total FROM p),
b AS (
  SELECT p.*, floor(p.gasto * 1000 / t.total) AS base,
         p.gasto * 1000 / t.total - floor(p.gasto * 1000 / t.total) AS resto
  FROM p, t
), o AS (
  SELECT b.*, row_number() OVER (ORDER BY resto DESC, pos) AS rk, 1000 - sum(base) OVER () AS faltan
  FROM b
)
SELECT tipo, categoria_id, nombre, gasto,
       round((base + CASE WHEN rk <= faltan THEN 1 ELSE 0 END) / 10.0, 1) AS participacion
FROM o ORDER BY pos
""")

_EXCLUIDAS = text("""
SELECT count(*) FROM (
  SELECT categoria_id FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= :mes AND fecha < CAST(:mes AS date) + interval '1 month'
  GROUP BY categoria_id HAVING -sum(importe) < 0
) x
""")

_CLASIFICACION = text("""
SELECT count(*) AS clasificables, count(*) FILTER (WHERE categoria_id IS NULL) AS pendientes,
       CASE WHEN count(*) > 0
            THEN round((count(*) - count(*) FILTER (WHERE categoria_id IS NULL)) * 100.0 / count(*), 1)
       END AS porcentaje_clasificado
FROM transacciones
WHERE usuario_id = :u AND tipo IN ('gasto', 'ingreso') AND anulada_en IS NULL
  AND fecha >= :mes AND fecha < CAST(:mes AS date) + interval '1 month'
""")

# Meses completos (anteriores al mes en curso) del rango con ingresos o gastos;
# un mes con solo transferencias no diluye los promedios.
_PROMEDIOS = text("""
WITH m AS (
  SELECT date_trunc('month', fecha) AS mes,
         COALESCE(sum(importe) FILTER (WHERE tipo = 'ingreso'), 0) AS ingreso,
         COALESCE(-sum(importe) FILTER (WHERE tipo = 'gasto'), 0) AS gasto
  FROM transacciones
  WHERE usuario_id = :u AND anulada_en IS NULL AND tipo IN ('ingreso', 'gasto')
    AND fecha >= CAST(:desde AS date) AND fecha < CAST(:hasta AS date) + interval '1 month'
    AND fecha < CAST(:actual AS date)
  GROUP BY 1
)
SELECT round(avg(ingreso), 2) AS ingreso, round(avg(gasto), 2) AS gasto,
       round(avg(ingreso - gasto), 2) AS balance, count(*) AS meses_incluidos
FROM m HAVING count(*) > 0
""")

_CALENDARIO = text("""
WITH d AS (
  SELECT CAST(g AS date) AS fecha
  FROM generate_series(CAST(:mes AS date), CAST(:mes AS date) + interval '1 month - 1 day',
                       interval '1 day') AS g
), t AS (
  SELECT fecha, -sum(importe) AS gasto, count(*) AS movimientos FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= :mes AND fecha < CAST(:mes AS date) + interval '1 month'
  GROUP BY fecha
), x AS (
  SELECT d.fecha, COALESCE(t.gasto, 0) AS gasto, COALESCE(t.movimientos, 0) AS movimientos
  FROM d LEFT JOIN t ON t.fecha = d.fecha
), mx AS (SELECT GREATEST(max(gasto), 0) AS maximo FROM x)
SELECT x.fecha,
       (extract(day FROM x.fecha)::int + extract(isodow FROM CAST(:mes AS date))::int - 2) / 7 + 1
         AS semana,
       extract(isodow FROM x.fecha)::int - 1 AS dia_semana,
       x.gasto, x.movimientos,
       CASE WHEN x.gasto <= 0 THEN 0 ELSE CAST(ceil(4 * x.gasto / mx.maximo) AS int) END AS nivel,
       mx.maximo
FROM x, mx ORDER BY x.fecha
""")


def _serie(sesion: Session, usuario_id: UUID, desde: date, hasta: date) -> list[dict]:
    r = sesion.execute(_SERIE, {"u": usuario_id, "desde": desde, "hasta": hasta})
    return [dict(f) for f in r.mappings()]


def _variacion(f: dict, campo: str) -> dict:
    return {
        "anterior": f[f"{campo}_ant"] if f["n_ant"] else None,
        "diferencia": f[f"{campo}_dif"],
        "porcentaje": f[f"{campo}_pct"],
    }


def dashboard(sesion: Session, usuario_id: UUID, mes: date) -> dict:
    f = _serie(sesion, usuario_id, mes, mes)[0]
    parametros = {"u": usuario_id, "mes": mes}
    categorias = sesion.execute(_CATEGORIAS, parametros).mappings().all()
    presupuestos = sesion.execute(_PRESUPUESTOS, parametros).mappings().all()
    total = sesion.execute(_PRESUPUESTO_TOTAL, parametros).mappings().first()
    distribucion = sesion.execute(_DISTRIBUCION, parametros).mappings().all()
    excluidas = sesion.execute(_EXCLUIDAS, parametros).scalar_one()
    clasificacion = sesion.execute(_CLASIFICACION, parametros).mappings().one()
    anterior = date(mes.year - (mes.month == 1), (mes.month - 2) % 12 + 1, 1)
    return {
        "mes": fecha_a_mes(mes),
        "parcial": mes == mes_actual(),
        "tiene_datos": f["n"] > 0,
        "ingreso": f["ingreso"] if f["n"] else CERO,
        "gasto": f["gasto"] if f["n"] else CERO,
        "balance": f["balance"] if f["n"] else CERO,
        "comparacion": {
            "mes_anterior": fecha_a_mes(anterior),
            "anterior_tiene_datos": f["n_ant"] > 0,
            "ingreso": _variacion(f, "ingreso"),
            "gasto": _variacion(f, "gasto"),
            "balance": _variacion(f, "balance"),
        },
        "categorias": [dict(c) for c in categorias],
        "presupuestos": [dict(p) for p in presupuestos],
        "presupuesto_total": dict(total) if total else None,
        "distribucion": {"partes": [dict(p) for p in distribucion], "excluidas": excluidas},
        "clasificacion": dict(clasificacion),
    }


def evolucion(sesion: Session, usuario_id: UUID, desde: date, hasta: date) -> dict:
    filas = _serie(sesion, usuario_id, desde, hasta)
    promedios = sesion.execute(_PROMEDIOS, {
        "u": usuario_id, "desde": desde, "hasta": hasta, "actual": mes_actual()}).mappings().first()
    return {
        "desde": fecha_a_mes(desde), "hasta": fecha_a_mes(hasta),
        "meses": [
            {"mes": fecha_a_mes(f["mes"]), "tiene_datos": f["n"] > 0, "ingreso": f["ingreso"],
             "gasto": f["gasto"], "balance": f["balance"]}
            for f in filas
        ],
        "promedios": dict(promedios) if promedios else None,
    }


def calendario(sesion: Session, usuario_id: UUID, mes: date) -> dict:
    filas = sesion.execute(_CALENDARIO, {"u": usuario_id, "mes": mes}).mappings().all()
    return {
        "mes": fecha_a_mes(mes), "maximo": filas[0]["maximo"],
        "dias": [{k: v for k, v in f.items() if k != "maximo"} for f in filas],
    }


def real_vs_previsto(sesion: Session, usuario_id: UUID, desde: date, hasta: date) -> dict:
    """Gasto real y total previsto. Solo los meses que ya empezaron tienen previsto: el de un mes
    futuro todavía se regenera y vive en `/predicciones` (§8)."""
    filas = _serie(sesion, usuario_id, desde, hasta)
    actual = mes_actual()
    previstos = {p.mes: p for p in sesion.scalars(select(Prediccion).where(
        Prediccion.usuario_id == usuario_id, Prediccion.ambito == "total",
        Prediccion.mes >= desde, Prediccion.mes <= min(hasta, actual),
        Prediccion.valor.is_not(None)))}
    meses = []
    for f in filas:
        p = previstos.get(f["mes"])
        meses.append({
            "mes": fecha_a_mes(f["mes"]), "tiene_datos": f["n"] > 0, "real": f["gasto"],
            "parcial": f["mes"] == actual,
            "previsto": p.valor if p else None, "previsto_minimo": p.minimo if p else None,
            "previsto_maximo": p.maximo if p else None,
        })
    return {
        "desde": fecha_a_mes(desde), "hasta": fecha_a_mes(hasta),
        "previsto_estado": "disponible" if previstos else "no_disponible", "meses": meses,
    }
