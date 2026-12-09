"""Métodos de predicción y su evaluación (arquitectura §8). Funciones puras: sin base de datos.

Todo es `Decimal` (jamás `float`). Las predicciones y los errores se redondean a centavos, de modo
que lo que se compara para elegir método es lo mismo que se muestra. La predicción no usa IA.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from math import ceil

from app.formato import sumar_meses
from app.modulos.consejos import reglas as R

Cat = str | None  # id de categoría; None = «Sin categoría»

CERO = Decimal("0.00")
CENT = Decimal("0.01")
MAX_MESES = 24            # meses de historia que se usan (los más recientes con datos)
MIN_ORIGEN = 3            # el origen móvil entrena con k >= 3 meses
MIN_SUAVIZADO = 12        # con esta historia el suavizado exponencial compite
MIN_ERRORES = 6           # con menos errores no se elige el método estadístico ni se usa el percentil
VENTANA = 3               # meses del promedio y de la búsqueda de recurrentes; cargos que definen uno
ALFAS = tuple(Decimal(i) / 10 for i in range(1, 10))  # 0.1 … 0.9
AMPLIACION_PCT = Decimal(30)   # 1–2 meses: el rango se amplía al menos ±30 %
MINIMO_PCT = Decimal(15)       # 3 meses: ± el mayor entre 15 % y (máx − mín) / 2
DIAS_FIN_MES = 5               # el último mes termina más de 5 días antes de fin de mes: aviso

BASE = "promedio_simple"
PRINCIPAL = "recurrentes_promedio"
SUAVIZADO = "suavizado_exponencial"
SUMA = "suma_categorias"
SIN_DATOS = "sin_datos"


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def _no_negativo(x: Decimal) -> Decimal:
    return q2(x) if x > 0 else CERO


def promedio(valores: list[Decimal]) -> Decimal:
    return sum(valores, Decimal(0)) / len(valores)


# -- datos de entrada -------------------------------------------------------------------------
@dataclass(frozen=True)
class Cargo:
    """Un gasto con comercio (importe positivo = dinero que salió)."""

    comercio: str
    fecha: date
    importe: Decimal
    categoria: Cat


@dataclass(frozen=True)
class Datos:
    """`meses`: meses completos con movimientos, ascendentes (hasta 24). `gasto[cat]`: gasto neto
    por mes, un valor por cada mes de `meses` (cero si hubo datos pero no gasto en la categoría)."""

    meses: list[date]
    gasto: dict[Cat, list[Decimal]]
    cargos: list[Cargo] = field(default_factory=list)

    def total(self) -> list[Decimal]:
        return [sum((s[i] for s in self.gasto.values()), Decimal(0)) for i in range(len(self.meses))]


@dataclass(frozen=True)
class Reglas:
    """Parámetros de la recurrencia (los mismos umbrales que la regla de suscripciones, §7)."""

    dias_min: int = 25
    dias_max: int = 35
    tolerancia_pct: Decimal = Decimal(10)


# -- avisos -----------------------------------------------------------------------------------
def advertencias(meses: list[date], ultimo_completo: date, ultima_fecha: date | None) -> list[dict]:
    """Avisos del conjunto. `ultimo_completo`: el último mes calendario completo (el anterior al
    en curso). `ultima_fecha`: fecha del último movimiento del último mes con datos."""
    if not meses:
        return [{"codigo": "sin_historia",
                 "mensaje": "Aún no hay un mes completo con movimientos: no se puede predecir."}]
    av: list[dict] = []
    if len(meses) < MIN_ORIGEN:
        n = len(meses)
        av.append({"codigo": "historia_insuficiente",
                   "mensaje": f"Solo hay {n} {'mes' if n == 1 else 'meses'} de historia: la predicción "
                              "es un promedio con un rango amplio y poco confiable. "
                              "Se recomiendan al menos 3 meses."})
    con_datos = set(meses)
    sin_datos, m = [], meses[0]
    while m <= ultimo_completo:
        if m not in con_datos:
            sin_datos.append(f"{m.year:04d}-{m.month:02d}")
        m = sumar_meses(m, 1)
    if sin_datos:
        av.append({"codigo": "meses_sin_datos", "meses": sin_datos,
                   "mensaje": "Se excluyeron meses sin movimientos (no cuentan como gasto cero): "
                              + ", ".join(sin_datos) + "."})
    if ultima_fecha is not None:
        fin = sumar_meses(meses[-1], 1)  # primer día del mes siguiente
        if (fin - ultima_fecha).days - 1 > DIAS_FIN_MES:
            av.append({"codigo": "ultimo_mes_incompleto",
                       "mensaje": "El último mes con datos termina más de 5 días antes de fin de mes: "
                                  "puede faltar información y la predicción quedar baja."})
    return av


# -- métodos ----------------------------------------------------------------------------------
def elegir_alfa(serie: list[Decimal]) -> Decimal:
    """Alfa de 0.1 a 0.9 con el menor MAE de pronóstico a un paso DENTRO de `serie` (el
    entrenamiento, nunca el futuro). Empate: el menor alfa (suaviza más)."""
    mejor, mejor_mae = ALFAS[0], None
    for alfa in ALFAS:
        nivel, suma = serie[0], Decimal(0)
        for y in serie[1:]:
            suma += abs(y - nivel)
            nivel = alfa * y + (1 - alfa) * nivel
        error = suma / max(1, len(serie) - 1)
        if mejor_mae is None or error < mejor_mae:
            mejor, mejor_mae = alfa, error
    return mejor


def suavizado(serie: list[Decimal]) -> tuple[Decimal, Decimal]:
    """Suavizado exponencial simple: (predicción, mínimo 0; alfa elegido con esta serie)."""
    alfa = elegir_alfa(serie)
    nivel = serie[0]
    for y in serie[1:]:
        nivel = alfa * y + (1 - alfa) * nivel
    return _no_negativo(nivel), alfa


@dataclass(frozen=True)
class Recurrente:
    comercio: str
    categoria: Cat   # la del último cargo
    valor: Decimal   # mediana de los 3 últimos cargos


def recurrentes(datos: Datos, k: int, reglas: Reglas) -> tuple[list[Recurrente], dict[Cat, Decimal]]:
    """Recurrentes con los primeros `k` meses (k >= 3): comercios con sus 3 últimos cargos dentro de
    los 3 últimos meses, separados 25–35 días y a ±10 % de la mediana. Devuelve también, por
    categoría, lo gastado en la ventana en esos comercios (sale del «resto»)."""
    ini, fin = datos.meses[k - VENTANA], sumar_meses(datos.meses[k - 1], 1)
    por_comercio: dict[str, list[Cargo]] = {}
    for c in datos.cargos:
        if ini <= c.fecha < fin:
            por_comercio.setdefault(c.comercio, []).append(c)
    hallados: list[Recurrente] = []
    excluido: dict[Cat, Decimal] = {}
    for comercio in sorted(por_comercio):
        cargos = sorted(por_comercio[comercio], key=lambda c: (c.fecha, c.importe, c.categoria or ""))
        por_id = {f"{i:06d}": c for i, c in enumerate(cargos)}
        r = R.recurrente_final([R.Cargo(i, c.fecha, c.importe) for i, c in por_id.items()], VENTANA,
                               reglas.dias_min, reglas.dias_max, reglas.tolerancia_pct)
        if r is None:
            continue
        hallados.append(Recurrente(comercio, por_id[r[0][-1].id].categoria, r[1]))
        for c in cargos:
            excluido[c.categoria] = excluido.get(c.categoria, Decimal(0)) + c.importe
    return hallados, excluido


@dataclass(frozen=True)
class Principal:
    valor: Decimal
    parte_recurrente: Decimal
    resto: Decimal


def predecir_principal(datos: Datos, k: int, reglas: Reglas
                       ) -> tuple[dict[Cat, Principal], list[Recurrente]]:
    """Por categoría, con los primeros `k` meses: recurrentes (medianas) + promedio de los 3 últimos
    meses del resto (lo gastado sin los comercios recurrentes), mínimo 0."""
    hallados, excluido = recurrentes(datos, k, reglas)
    rec: dict[Cat, Decimal] = {}
    for r in hallados:
        rec[r.categoria] = rec.get(r.categoria, Decimal(0)) + r.valor
    res = {}
    for cat, serie in datos.gasto.items():
        resto = (sum(serie[k - VENTANA:k], Decimal(0)) - excluido.get(cat, Decimal(0))) / VENTANA
        resto = max(resto, Decimal(0))  # un reembolso ajeno no anula un cargo recurrente
        parte = rec.get(cat, Decimal(0))
        res[cat] = Principal(_no_negativo(parte + resto), q2(parte), q2(resto))
    return res, hallados


# -- evaluación y selección -------------------------------------------------------------------
def mae(errores: list[Decimal]) -> Decimal | None:
    return q2(sum(errores, Decimal(0)) / len(errores)) if errores else None


def seleccionar(maes: dict[str, Decimal | None], n_errores: int, por_defecto: str) -> str:
    """Menor MAE (a centavos); empate: el promedio simple, luego el método principal. Con menos de
    6 errores no se elige el estadístico y manda `por_defecto`."""
    if n_errores < MIN_ERRORES:
        return por_defecto
    orden = [m for m in (BASE, PRINCIPAL, SUAVIZADO) if maes.get(m) is not None]
    if not orden:
        return por_defecto
    return min(orden, key=lambda m: (maes[m], orden.index(m)))


def percentil_80(errores: list[Decimal]) -> Decimal:
    """Posición `ceil(0.8 n)` (desde 1) de los errores ordenados."""
    orden = sorted(errores)
    return orden[ceil(Decimal("0.8") * len(orden)) - 1]


def rango(valor: Decimal, errores: list[Decimal], serie: list[Decimal]) -> tuple[Decimal, Decimal]:
    """Rango empírico (sin garantía de cobertura), mínimo 0.

    1–2 meses de historia: mínimo y máximo de la serie, ampliado al menos ±30 %. Con 3 meses (sin
    errores): ± el mayor entre 15 % del valor y (máx − mín) / 2. Con 1–5 errores: ± el mayor. Con 6
    o más: ± el percentil 80."""
    if len(serie) < MIN_ORIGEN:
        bajo = min(min(serie), valor * (100 - AMPLIACION_PCT) / 100)
        alto = max(max(serie), valor * (100 + AMPLIACION_PCT) / 100)
        return _no_negativo(min(bajo, valor)), q2(max(alto, valor))
    if not errores:
        mitad = max(valor * MINIMO_PCT / 100, (max(serie) - min(serie)) / 2)
    elif len(errores) < MIN_ERRORES:
        mitad = max(errores)
    else:
        mitad = percentil_80(errores)
    return _no_negativo(min(valor - mitad, valor)), q2(max(valor + mitad, valor))


@dataclass(frozen=True)
class Fila:
    metodo: str
    valor: Decimal | None
    minimo: Decimal | None
    maximo: Decimal | None
    mae_modelo: Decimal | None
    mae_base: Decimal | None
    n_errores: int = 0
    alfa: Decimal | None = None
    recurrentes: list[dict] = field(default_factory=list)
    resto: Decimal | None = None


@dataclass(frozen=True)
class Calculo:
    meses_historia: int
    total: Fila
    categorias: dict[Cat, Fila]


def calcular(datos: Datos, reglas: Reglas = Reglas()) -> Calculo:
    """Predicción del mes siguiente a `datos.meses[-1]`, total y por categoría, con su evaluación.

    Evaluación con origen móvil: con los primeros k meses (k >= 3) se predice el mes k + 1 y se
    compara con lo real. El total suma las categorías, pero su rango sale de los errores del total
    (la suma de las predicciones elegidas frente al gasto real total en cada origen)."""
    n = len(datos.meses)
    if n == 0:
        return Calculo(0, Fila(SIN_DATOS, None, None, None, None, None), {})
    cats = {c: s for c, s in datos.gasto.items() if any(v != 0 for v in s)}
    sub = Datos(datos.meses, cats, datos.cargos)
    total_serie = sub.total()
    origenes = range(MIN_ORIGEN, n)  # vacío si n < 3
    por_origen = {k: predecir_principal(sub, k, reglas)[0] for k in origenes}
    final, hallados = predecir_principal(sub, n, reglas) if n >= MIN_ORIGEN else ({}, [])
    suma_elegidas = {k: Decimal(0) for k in origenes}
    filas: dict[Cat, Fila] = {}
    valor_total = Decimal(0)
    for cat, serie in cats.items():
        base = _no_negativo(promedio(serie))  # con reembolsos netos el promedio puede ser negativo
        if n < MIN_ORIGEN:  # 1–2 meses: promedio simple, rango por mínimo y máximo
            lo, hi = rango(base, [], serie)
            filas[cat] = Fila(BASE, base, lo, hi, None, None)
            valor_total += base
            continue
        pred: dict[str, dict[int, Decimal]] = {
            BASE: {k: _no_negativo(promedio(serie[:k])) for k in origenes},
            PRINCIPAL: {k: por_origen[k][cat].valor for k in origenes}}
        if n >= MIN_SUAVIZADO:
            pred[SUAVIZADO] = {k: suavizado(serie[:k])[0] for k in origenes}
        err = {m: [abs(p[k] - serie[k]) for k in origenes] for m, p in pred.items()}
        maes = {m: mae(e) for m, e in err.items()}
        # Con 3–11 meses manda el método principal; desde 12 compite con el suavizado y la base.
        elegido = seleccionar(maes, len(origenes), PRINCIPAL) if SUAVIZADO in pred else PRINCIPAL
        alfa = None
        if elegido == BASE:
            valor = base
        elif elegido == SUAVIZADO:
            valor, alfa = suavizado(serie)
        else:
            valor = final[cat].valor
        lo, hi = rango(valor, err[elegido], serie)
        recs = [{"comercio": r.comercio, "valor": format(q2(r.valor), "f")}
                for r in hallados if r.categoria == cat]
        filas[cat] = Fila(
            elegido, valor, lo, hi, maes[elegido], maes[BASE], len(origenes), alfa,
            recs if elegido == PRINCIPAL else [], final[cat].resto if elegido == PRINCIPAL else None)
        valor_total += valor
        for k in origenes:
            suma_elegidas[k] += pred[elegido][k]
    valor_total = q2(valor_total)
    if n < MIN_ORIGEN:
        lo, hi = rango(valor_total, [], total_serie)
        return Calculo(n, Fila(SUMA, valor_total, lo, hi, None, None), filas)
    err_total = [abs(suma_elegidas[k] - total_serie[k]) for k in origenes]
    err_base = [abs(_no_negativo(promedio(total_serie[:k])) - total_serie[k]) for k in origenes]
    lo, hi = rango(valor_total, err_total, total_serie)
    return Calculo(n, Fila(SUMA, valor_total, lo, hi, mae(err_total), mae(err_base), len(origenes)), filas)
