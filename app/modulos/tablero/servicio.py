"""Cifras del dashboard y de los gráficos (arquitectura §3 Convenciones).

Todo se calcula en SQL con `numeric`; Python solo ordena y da forma al JSON. Gasto neto =
`-SUM(importe)` con `tipo='gasto'` (un reembolso es gasto positivo); ingreso = `SUM` con
`tipo='ingreso'`; transferencias y anuladas no cuentan. Un mes sin movimientos no es un mes en cero.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.comun import fecha_a_mes
from app.errores import ErrorApi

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
       COALESCE(g.gasto, 0) > p.importe AS excedido
FROM presupuestos p
JOIN categorias c ON c.usuario_id = p.usuario_id AND c.id = p.categoria_id
LEFT JOIN g ON g.categoria_id = p.categoria_id
WHERE p.usuario_id = :u AND p.mes = :mes
ORDER BY c.nombre, p.categoria_id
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
    }


def evolucion(sesion: Session, usuario_id: UUID, desde: date, hasta: date) -> dict:
    filas = _serie(sesion, usuario_id, desde, hasta)
    return {
        "desde": fecha_a_mes(desde), "hasta": fecha_a_mes(hasta),
        "meses": [
            {"mes": fecha_a_mes(f["mes"]), "tiene_datos": f["n"] > 0, "ingreso": f["ingreso"],
             "gasto": f["gasto"], "balance": f["balance"]}
            for f in filas
        ],
    }


def real_vs_previsto(sesion: Session, usuario_id: UUID, desde: date, hasta: date) -> dict:
    filas = _serie(sesion, usuario_id, desde, hasta)
    return {
        "desde": fecha_a_mes(desde), "hasta": fecha_a_mes(hasta),
        "meses": [
            {"mes": fecha_a_mes(f["mes"]), "tiene_datos": f["n"] > 0, "real": f["gasto"]}
            for f in filas
        ],
    }
