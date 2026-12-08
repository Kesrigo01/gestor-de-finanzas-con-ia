"""Dashboard y gráficos: las cifras SQL se comparan con una suma independiente en Decimal."""

import math
import random
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pytest

from app.modulos.tablero import servicio
from pruebas.api.helpers import A

D0 = Decimal("0.00")


def _categorias(c) -> dict[str, dict]:
    return {x["nombre"]: x for x in c.get(f"{A}/categorias?limite=200").json()["items"]}


def _tx(c, cuenta, fecha, importe, tipo, descripcion="sintético", categoria=None):
    r = c.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": fecha, "importe": importe, "tipo": tipo,
        "descripcion": descripcion, "categoria_id": categoria})
    assert r.status_code == 201, r.text
    return r.json()


def _dash(c, mes):
    r = c.get(f"{A}/dashboard", params={"mes": mes})
    assert r.status_code == 200, r.text
    return r.json()


def _pct(dif: Decimal, base: Decimal):
    return None if base <= 0 else (dif * 100 / base).quantize(Decimal("0.1"), ROUND_HALF_UP)


def _independiente(c, mes: str):
    """Suma en Python (Decimal) desde el listado de la API, incluidas las anuladas para excluirlas."""
    items, cursor = [], None
    while True:
        r = c.get(f"{A}/transacciones", params={"limite": 200, "cursor": cursor,
                                                 "incluir_anuladas": "true"}).json()
        items += r["items"]
        cursor = r["siguiente"]
        if not cursor:
            break
    vivas = [t for t in items if t["anulada_en"] is None and t["fecha"].startswith(mes)]
    ingreso = sum((Decimal(t["importe"]) for t in vivas if t["tipo"] == "ingreso"), D0)
    gasto = -sum((Decimal(t["importe"]) for t in vivas if t["tipo"] == "gasto"), D0)
    por_cat = defaultdict(lambda: D0)
    for t in vivas:
        if t["tipo"] == "gasto":
            por_cat[t["categoria_id"]] -= Decimal(t["importe"])
    return {"n": len(vivas), "ingreso": ingreso, "gasto": gasto, "balance": ingreso - gasto,
            "cats": dict(por_cat)}


def _mes_ant(mes: str) -> str:
    a, m = map(int, mes.split("-"))
    return f"{a - (m == 1)}-{(m - 2) % 12 + 1:02d}"


def test_invariante_sql_igual_a_suma_independiente(cliente, cuenta):
    azar = random.Random(20261202)
    cats = _categorias(cliente)
    gastos = [cats[n]["id"] for n in ("Vivienda", "Alimentación", "Transporte")] + [None]
    ingresos = [cats["Salario"]["id"], None]
    for mes in ("2025-12", "2026-01", "2026-02", "2026-03"):
        for _ in range(30):
            dia = f"{mes}-{azar.randint(1, 28):02d}"
            tipo = azar.choice(["gasto", "gasto", "gasto", "ingreso", "transferencia"])
            monto = Decimal(azar.randint(1, 900_000_00)) / 100
            if tipo == "gasto":
                imp = monto if azar.random() < 0.12 else -monto  # reembolso: gasto positivo
                cat = azar.choice(gastos)
            elif tipo == "ingreso":
                imp, cat = monto, azar.choice(ingresos)
            else:
                imp, cat = -monto, None
            t = _tx(cliente, cuenta, dia, format(imp.quantize(Decimal("0.01")), "f"), tipo,
                    categoria=cat)
            if azar.random() < 0.1:
                assert cliente.delete(f"{A}/transacciones/{t['id']}").status_code == 204
    vivienda = cats["Vivienda"]["id"]
    cliente.put(f"{A}/presupuestos/{vivienda}/2026-03", json={"importe": "1234567.89"})

    for mes in ("2026-01", "2026-02", "2026-03"):
        d = _dash(cliente, mes)
        mio, ant = _independiente(cliente, mes), _independiente(cliente, _mes_ant(mes))
        assert Decimal(d["ingreso"]) == mio["ingreso"]
        assert Decimal(d["gasto"]) == mio["gasto"]
        assert Decimal(d["balance"]) == mio["balance"] == Decimal(d["ingreso"]) - Decimal(d["gasto"])
        assert {c["categoria_id"]: Decimal(c["gasto"]) for c in d["categorias"]} == mio["cats"]
        assert sum(Decimal(c["gasto"]) for c in d["categorias"]) == mio["gasto"]
        for c in d["categorias"]:
            previo = ant["cats"].get(c["categoria_id"], D0)
            assert Decimal(c["anterior"]) == previo
            assert Decimal(c["diferencia"]) == Decimal(c["gasto"]) - previo
            esperado = _pct(Decimal(c["gasto"]) - previo, previo)
            assert (None if c["porcentaje"] is None else Decimal(c["porcentaje"])) == esperado
        cmp_ = d["comparacion"]
        assert cmp_["mes_anterior"] == _mes_ant(mes) and cmp_["anterior_tiene_datos"] is True
        for campo in ("ingreso", "gasto", "balance"):
            v = cmp_[campo]
            assert Decimal(v["anterior"]) == ant[campo]
            dif = mio[campo] - ant[campo]
            assert Decimal(v["diferencia"]) == dif
            esperado = _pct(dif, ant[campo])
            assert (None if v["porcentaje"] is None else Decimal(v["porcentaje"])) == esperado
    d = _dash(cliente, "2026-03")
    linea = next(p for p in d["presupuestos"] if p["categoria_id"] == vivienda)
    gastado = _independiente(cliente, "2026-03")["cats"].get(vivienda, D0)
    assert Decimal(linea["gastado"]) == gastado
    assert Decimal(linea["restante"]) == Decimal("1234567.89") - gastado
    assert linea["excedido"] is (gastado > Decimal("1234567.89"))
    assert linea["porcentaje_usado"] == str(
        (gastado * 100 / Decimal("1234567.89")).quantize(Decimal("0.1"), ROUND_HALF_UP))

    ev = cliente.get(f"{A}/graficos/evolucion", params={"desde": "2025-12", "hasta": "2026-03"}).json()
    assert [m["mes"] for m in ev["meses"]] == ["2025-12", "2026-01", "2026-02", "2026-03"]
    for m in ev["meses"]:
        mio = _independiente(cliente, m["mes"])
        assert (Decimal(m["ingreso"]), Decimal(m["gasto"]), Decimal(m["balance"])) == (
            mio["ingreso"], mio["gasto"], mio["balance"])
    rv = cliente.get(f"{A}/graficos/real-vs-previsto",
                     params={"desde": "2026-02", "hasta": "2026-03"}).json()
    assert rv["previsto_estado"] == "no_disponible"
    assert [m["previsto"] for m in rv["meses"]] == [None, None]
    assert all("presupuesto" not in m for m in rv["meses"])  # el presupuesto va por categoría
    assert Decimal(rv["meses"][1]["real"]) == _independiente(cliente, "2026-03")["gasto"]


def test_dinero_siempre_como_cadena(cliente, cuenta):
    _tx(cliente, cuenta, "2026-03-05", "-100.50", "gasto")
    d = _dash(cliente, "2026-03")
    for campo in ("ingreso", "gasto", "balance"):
        assert isinstance(d[campo], str)
    assert d["gasto"] == "100.50" and d["categorias"][0]["gasto"] == "100.50"


def test_mes_vacio_no_es_mes_en_cero(cliente, cuenta):
    d = _dash(cliente, "2026-05")
    assert d["tiene_datos"] is False
    assert (d["ingreso"], d["gasto"], d["balance"]) == ("0.00", "0.00", "0.00")
    assert d["categorias"] == [] and d["presupuestos"] == []
    assert d["comparacion"]["anterior_tiene_datos"] is False
    for campo in ("ingreso", "gasto", "balance"):
        assert d["comparacion"][campo] == {"anterior": None, "diferencia": None, "porcentaje": None}
    _tx(cliente, cuenta, "2026-03-05", "-100.00", "gasto")
    ev = cliente.get(f"{A}/graficos/evolucion", params={"desde": "2026-02", "hasta": "2026-04"}).json()
    assert [(m["mes"], m["tiene_datos"], m["gasto"]) for m in ev["meses"]] == [
        ("2026-02", False, None), ("2026-03", True, "100.00"), ("2026-04", False, None)]
    assert ev["meses"][0]["ingreso"] is None and ev["meses"][0]["balance"] is None
    rv = cliente.get(f"{A}/graficos/real-vs-previsto",
                     params={"desde": "2026-02", "hasta": "2026-03"}).json()
    assert rv["meses"][0]["real"] is None and rv["meses"][1]["real"] == "100.00"


def test_mes_con_datos_pero_sin_gasto_es_cero(cliente, cuenta):
    _tx(cliente, cuenta, "2026-03-05", "500.00", "ingreso")
    ev = cliente.get(f"{A}/graficos/evolucion", params={"desde": "2026-03", "hasta": "2026-03"}).json()
    assert ev["meses"][0] == {"mes": "2026-03", "tiene_datos": True, "ingreso": "500.00",
                              "gasto": "0.00", "balance": "500.00"}


def test_reembolsos_restan_del_gasto(cliente, cuenta):
    cats = _categorias(cliente)
    ali = cats["Alimentación"]["id"]
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto", categoria=ali)
    _tx(cliente, cuenta, "2026-03-09", "30.00", "gasto", "reembolso", categoria=ali)
    d = _dash(cliente, "2026-03")
    assert d["gasto"] == "70.00" and d["categorias"][0]["gasto"] == "70.00"
    assert d["ingreso"] == "0.00" and d["balance"] == "-70.00"
    # reembolso mayor que el gasto: la categoría queda negativa y no se pierde
    _tx(cliente, cuenta, "2026-03-10", "200.00", "gasto", "devolución grande", categoria=ali)
    assert _dash(cliente, "2026-03")["gasto"] == "-130.00"


def test_transferencias_y_anuladas_no_cuentan(cliente, cuenta):
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto")
    _tx(cliente, cuenta, "2026-03-03", "-999.00", "transferencia", "pago tarjeta")
    _tx(cliente, cuenta, "2026-03-03", "999.00", "transferencia", "abono tarjeta")
    anulada = _tx(cliente, cuenta, "2026-03-04", "-5000.00", "gasto", "anulada")
    anulada_ing = _tx(cliente, cuenta, "2026-03-04", "7000.00", "ingreso", "anulado")
    for t in (anulada, anulada_ing):
        assert cliente.delete(f"{A}/transacciones/{t['id']}").status_code == 204
    d = _dash(cliente, "2026-03")
    assert (d["ingreso"], d["gasto"], d["balance"]) == ("0.00", "100.00", "-100.00")
    assert [c["nombre"] for c in d["categorias"]] == ["Sin categoría"]
    # un mes con solo transferencias tiene datos pero cifras en cero
    _tx(cliente, cuenta, "2026-04-02", "-50.00", "transferencia")
    d = _dash(cliente, "2026-04")
    assert d["tiene_datos"] is True and d["gasto"] == "0.00"
    # un mes con solo anuladas no tiene datos
    solo = _tx(cliente, cuenta, "2026-06-02", "-50.00", "gasto")
    cliente.delete(f"{A}/transacciones/{solo['id']}")
    assert _dash(cliente, "2026-06")["tiene_datos"] is False


def test_sin_categoria_y_nombre_de_categoria(cliente, cuenta):
    cats = _categorias(cliente)
    _tx(cliente, cuenta, "2026-03-02", "-10.00", "gasto")
    _tx(cliente, cuenta, "2026-03-03", "-40.00", "gasto", categoria=cats["Salud"]["id"])
    c = _dash(cliente, "2026-03")["categorias"]
    assert [(x["nombre"], x["categoria_id"], x["gasto"]) for x in c] == [
        ("Salud", cats["Salud"]["id"], "40.00"), ("Sin categoría", None, "10.00")]


def test_mes_anterior_cero_o_negativo_da_porcentaje_nulo(cliente, cuenta):
    # febrero: solo ingresos (gasto 0, balance positivo); marzo: gasto 100 e ingreso 0
    _tx(cliente, cuenta, "2026-02-02", "1000.00", "ingreso")
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto")
    c = _dash(cliente, "2026-03")["comparacion"]
    assert c["anterior_tiene_datos"] is True
    assert c["gasto"] == {"anterior": "0.00", "diferencia": "100.00", "porcentaje": None}
    assert c["ingreso"] == {"anterior": "1000.00", "diferencia": "-1000.00", "porcentaje": "-100.0"}
    assert c["balance"]["anterior"] == "1000.00" and c["balance"]["diferencia"] == "-1100.00"
    assert c["balance"]["porcentaje"] == "-110.0"
    # abril: balance anterior negativo -> sin porcentaje aunque haya diferencia
    _tx(cliente, cuenta, "2026-04-02", "-20.00", "gasto")
    c = _dash(cliente, "2026-04")["comparacion"]
    assert c["balance"] == {"anterior": "-100.00", "diferencia": "80.00", "porcentaje": None}
    assert c["gasto"]["porcentaje"] == "-80.0"


def test_cambio_de_anio_compara_con_diciembre(cliente, cuenta):
    _tx(cliente, cuenta, "2025-12-15", "-200.00", "gasto")
    _tx(cliente, cuenta, "2026-01-15", "-300.00", "gasto")
    c = _dash(cliente, "2026-01")["comparacion"]
    assert c["mes_anterior"] == "2025-12"
    assert c["gasto"] == {"anterior": "200.00", "diferencia": "100.00", "porcentaje": "50.0"}


def test_presupuestos_sin_gasto_y_tope_cero(cliente, cuenta):
    cats = _categorias(cliente)
    cliente.put(f"{A}/presupuestos/{cats['Salud']['id']}/2026-03", json={"importe": "300.00"})
    cliente.put(f"{A}/presupuestos/{cats['Ropa']['id']}/2026-03", json={"importe": "0.00"})
    _tx(cliente, cuenta, "2026-03-02", "-20.00", "gasto", categoria=cats["Ropa"]["id"])
    p = {x["nombre"]: x for x in _dash(cliente, "2026-03")["presupuestos"]}
    assert p["Salud"] | {"categoria_id": None} == {
        "categoria_id": None, "nombre": "Salud", "presupuesto": "300.00", "gastado": "0.00",
        "restante": "300.00", "porcentaje_usado": "0.0", "excedido": False}
    # presupuesto 0 = «sin tope»: ni porcentaje ni excedido, también en el servidor
    assert p["Ropa"]["porcentaje_usado"] is None and p["Ropa"]["excedido"] is False
    assert p["Ropa"]["restante"] == "-20.00"
    # los presupuestos de otro mes no aparecen
    assert _dash(cliente, "2026-04")["presupuestos"] == []


def test_pendientes_sin_datos_inventados(cliente, cuenta):
    _tx(cliente, cuenta, "2026-03-02", "-20.00", "gasto")
    d = _dash(cliente, "2026-03")
    for k in ("resumen", "consejos", "prevision"):
        assert d[k] == {"estado": "no_disponible"}


def test_mes_en_curso_es_parcial(cliente, cuenta, monkeypatch):
    monkeypatch.setattr(servicio, "hoy", lambda: date(2026, 3, 15))
    assert _dash(cliente, "2026-03")["parcial"] is True
    assert _dash(cliente, "2026-02")["parcial"] is False
    assert _dash(cliente, "2026-03")["comparacion"]["mes_anterior"] == "2026-02"
    # sin parámetros: mes en curso en America/Bogota
    assert cliente.get(f"{A}/dashboard").json()["mes"] == "2026-03"
    ev = cliente.get(f"{A}/graficos/evolucion").json()
    assert (ev["desde"], ev["hasta"], len(ev["meses"])) == ("2025-04", "2026-03", 12)


@pytest.mark.parametrize("ruta,params", [
    ("dashboard", {"mes": "2026-13"}), ("dashboard", {"mes": "marzo"}),
    ("graficos/evolucion", {"desde": "2026-03", "hasta": "2026-01"}),
    ("graficos/evolucion", {"desde": "2020-01", "hasta": "2026-01"}),
    ("graficos/real-vs-previsto", {"desde": "x"}),
    ("dashboard", {"mes": "0000-01"}), ("dashboard", {"mes": "0001-01"}),
    ("dashboard", {"mes": "9999-12"}), ("dashboard", {"mes": "1999-12"}),
    ("graficos/evolucion", {"desde": "0001-01", "hasta": "0001-03"}),
    ("graficos/evolucion", {"desde": "9998-01", "hasta": "9999-12"}),
    ("graficos/real-vs-previsto", {"desde": "2101-01", "hasta": "2101-02"}),
    ("presupuestos", {"mes": "0001-01"}),
])
def test_parametros_invalidos(cliente, ruta, params):
    r = cliente.get(f"{A}/{ruta}", params=params)
    assert r.status_code == 422 and r.headers["content-type"].startswith("application/problem+json")


def test_aislamiento_entre_usuarios(cliente, cliente_b, cuenta):
    cats = _categorias(cliente)
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto", categoria=cats["Salud"]["id"])
    cliente.put(f"{A}/presupuestos/{cats['Salud']['id']}/2026-03", json={"importe": "50.00"})
    d = _dash(cliente_b, "2026-03")
    assert d["tiene_datos"] is False and d["gasto"] == "0.00"
    assert d["categorias"] == [] and d["presupuestos"] == []
    ev = cliente_b.get(f"{A}/graficos/evolucion", params={"desde": "2026-03", "hasta": "2026-03"}).json()
    assert ev["meses"][0]["tiene_datos"] is False
    rv = cliente_b.get(f"{A}/graficos/real-vs-previsto",
                       params={"desde": "2026-03", "hasta": "2026-03"}).json()
    assert rv["meses"][0]["real"] is None and "presupuesto" not in rv["meses"][0]
    assert _dash(cliente, "2026-03")["gasto"] == "100.00"


def test_lectura_sin_cache(cliente, cuenta):
    r = cliente.get(f"{A}/dashboard", params={"mes": "2026-03"})
    assert r.headers["cache-control"] == "no-store"


# --- Datos nuevos del servidor (diseño visual §2) ---------------------------------------------


def _cal(c, mes):
    r = c.get(f"{A}/graficos/calendario", params={"mes": mes})
    assert r.status_code == 200, r.text
    return r.json()


def test_presupuesto_total_solo_categorias_con_tope(cliente, cuenta):
    cats = _categorias(cliente)
    assert _dash(cliente, "2026-03")["presupuesto_total"] is None
    cliente.put(f"{A}/presupuestos/{cats['Ropa']['id']}/2026-03", json={"importe": "0.00"})
    _tx(cliente, cuenta, "2026-03-02", "-20.00", "gasto", categoria=cats["Ropa"]["id"])
    # solo con presupuesto 0 («sin tope»): sin medidor
    assert _dash(cliente, "2026-03")["presupuesto_total"] is None
    cliente.put(f"{A}/presupuestos/{cats['Salud']['id']}/2026-03", json={"importe": "300.00"})
    cliente.put(f"{A}/presupuestos/{cats['Entretenimiento']['id']}/2026-03", json={"importe": "200.50"})
    _tx(cliente, cuenta, "2026-03-03", "-100.10", "gasto", categoria=cats["Salud"]["id"])
    _tx(cliente, cuenta, "2026-03-04", "-300.55", "gasto", categoria=cats["Entretenimiento"]["id"])
    _tx(cliente, cuenta, "2026-03-04", "-999.00", "gasto")  # sin categoría: no entra
    anulada = _tx(cliente, cuenta, "2026-03-05", "-777.00", "gasto", categoria=cats["Salud"]["id"])
    cliente.delete(f"{A}/transacciones/{anulada['id']}")
    t = _dash(cliente, "2026-03")["presupuesto_total"]
    assert t == {"presupuesto": "500.50", "gastado": "400.65", "restante": "99.85",
                 "porcentaje_usado": "80.0", "excedido": False, "categorias": ["Entretenimiento", "Salud"]}
    _tx(cliente, cuenta, "2026-03-06", "-200.00", "gasto", categoria=cats["Salud"]["id"])
    t = _dash(cliente, "2026-03")["presupuesto_total"]
    assert t["excedido"] is True and t["restante"] == "-100.15" and t["porcentaje_usado"] == "120.0"


def test_dona_cuatro_mas_otras_suma_cien(cliente, cuenta):
    cats = _categorias(cliente)
    nombres = ["Vivienda", "Alimentación", "Transporte", "Salud", "Entretenimiento", "Ropa"]
    montos = ["100.00", "100.00", "100.00", "100.00", "100.00", "100.00"]  # 16,666…: residuos iguales
    for n, m in zip(nombres, montos, strict=True):
        _tx(cliente, cuenta, "2026-03-02", f"-{m}", "gasto", categoria=cats[n]["id"])
    _tx(cliente, cuenta, "2026-03-03", "-100.00", "gasto")  # sin categoría
    d = _dash(cliente, "2026-03")["distribucion"]
    partes = d["partes"]
    assert len(partes) == 5 and partes[-1]["tipo"] == "otras" and partes[-1]["categoria_id"] is None
    assert partes[-1]["nombre"] == "Otras" and partes[-1]["gasto"] == "300.00"
    assert sum(Decimal(p["gasto"]) for p in partes) == Decimal("700.00")
    assert sum(Decimal(p["participacion"]) for p in partes) == Decimal("100.0")
    assert all(p["tipo"] in ("categoria", "sin_categoria") for p in partes[:-1])
    assert all(len(p["participacion"].split(".")[1]) == 1 for p in partes)
    assert d["excluidas"] == 0


def test_dona_pocas_categorias_sin_otras_y_reembolso_excluido(cliente, cuenta):
    cats = _categorias(cliente)
    _tx(cliente, cuenta, "2026-03-02", "-300.00", "gasto", categoria=cats["Salud"]["id"])
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto")
    _tx(cliente, cuenta, "2026-03-03", "50.00", "gasto", categoria=cats["Ropa"]["id"])  # reembolso neto
    _tx(cliente, cuenta, "2026-03-03", "-70.00", "transferencia")
    d = _dash(cliente, "2026-03")["distribucion"]
    assert [(p["tipo"], p["nombre"], p["gasto"], p["participacion"]) for p in d["partes"]] == [
        ("categoria", "Salud", "300.00", "75.0"), ("sin_categoria", "Sin categoría", "100.00", "25.0")]
    assert d["excluidas"] == 1
    vacio = _dash(cliente, "2026-04")["distribucion"]
    assert vacio == {"partes": [], "excluidas": 0}


def test_dona_participacion_por_mayor_residuo(cliente, cuenta):
    cats = _categorias(cliente)
    for n, m in (("Salud", "1"), ("Ropa", "1"), ("Entretenimiento", "1")):
        _tx(cliente, cuenta, "2026-03-02", f"-{m}.00", "gasto", categoria=cats[n]["id"])
    d = _dash(cliente, "2026-03")["distribucion"]["partes"]
    assert sorted(p["participacion"] for p in d) == ["33.3", "33.3", "33.4"]


def test_clasificacion_del_mes(cliente, cuenta):
    cats = _categorias(cliente)
    assert _dash(cliente, "2026-03")["clasificacion"] == {
        "clasificables": 0, "pendientes": 0, "porcentaje_clasificado": None}
    _tx(cliente, cuenta, "2026-03-02", "-10.00", "gasto", categoria=cats["Salud"]["id"])
    _tx(cliente, cuenta, "2026-03-02", "-10.00", "gasto")
    _tx(cliente, cuenta, "2026-03-02", "10.00", "ingreso", categoria=cats["Salario"]["id"])
    _tx(cliente, cuenta, "2026-03-02", "-10.00", "transferencia")  # no es clasificable
    x = _tx(cliente, cuenta, "2026-03-02", "-10.00", "gasto")
    cliente.delete(f"{A}/transacciones/{x['id']}")  # anulada: no cuenta
    _tx(cliente, cuenta, "2026-04-02", "-10.00", "gasto")  # otro mes
    assert _dash(cliente, "2026-03")["clasificacion"] == {
        "clasificables": 3, "pendientes": 1, "porcentaje_clasificado": "66.7"}


def test_promedios_solo_meses_completos_con_datos(cliente, cuenta, monkeypatch):
    monkeypatch.setattr(servicio, "hoy", lambda: date(2026, 3, 15))
    params = {"desde": "2025-12", "hasta": "2026-03"}
    assert cliente.get(f"{A}/graficos/evolucion", params=params).json()["promedios"] is None
    _tx(cliente, cuenta, "2025-12-02", "-100.00", "gasto")
    _tx(cliente, cuenta, "2025-12-03", "1000.00", "ingreso")
    _tx(cliente, cuenta, "2026-02-02", "-201.00", "gasto")
    _tx(cliente, cuenta, "2026-02-03", "500.00", "ingreso")
    _tx(cliente, cuenta, "2026-03-02", "-9999.00", "gasto")  # mes en curso: fuera
    ev = cliente.get(f"{A}/graficos/evolucion", params=params).json()
    assert ev["promedios"] == {"ingreso": "750.00", "gasto": "150.50", "balance": "599.50",
                               "meses_incluidos": 2}  # enero sin datos no cuenta
    # un mes con solo transferencias se ve en la serie, pero no diluye los promedios
    _tx(cliente, cuenta, "2026-01-10", "-5000.00", "transferencia", "pago tarjeta")
    ev = cliente.get(f"{A}/graficos/evolucion", params=params).json()
    assert ev["promedios"]["meses_incluidos"] == 2 and ev["promedios"]["gasto"] == "150.50"
    assert [m["tiene_datos"] for m in ev["meses"]] == [True, True, True, True]
    solo_actual = cliente.get(f"{A}/graficos/evolucion",
                              params={"desde": "2026-03", "hasta": "2026-03"}).json()
    assert solo_actual["promedios"] is None


@pytest.mark.parametrize("mes,dias,primera_dow", [
    ("2026-02", 28, 6), ("2028-02", 29, 1), ("2026-03", 31, 6), ("2026-06", 30, 0)])
def test_calendario_estructura_de_semanas(cliente, mes, dias, primera_dow):
    c = _cal(cliente, mes)
    assert len(c["dias"]) == dias and c["maximo"] == "0.00" and c["mes"] == mes
    assert [d["fecha"] for d in c["dias"]] == [f"{mes}-{i:02d}" for i in range(1, dias + 1)]
    for i, d in enumerate(c["dias"]):
        esperado = date.fromisoformat(d["fecha"])
        assert d["dia_semana"] == esperado.weekday()
        assert d["semana"] == (i + primera_dow) // 7 + 1
        assert (d["gasto"], d["movimientos"], d["nivel"]) == ("0.00", 0, 0)
    assert c["dias"][0]["dia_semana"] == date.fromisoformat(f"{mes}-01").weekday()
    assert c["dias"][0]["semana"] == 1


def test_calendario_gasto_neto_nivel_y_exclusiones(cliente, cuenta):
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto")
    _tx(cliente, cuenta, "2026-03-02", "-300.00", "gasto")  # día 2: 400,00
    _tx(cliente, cuenta, "2026-03-03", "-100.00", "gasto")
    _tx(cliente, cuenta, "2026-03-04", "-300.00", "gasto")
    _tx(cliente, cuenta, "2026-03-05", "-1000.00", "gasto")
    _tx(cliente, cuenta, "2026-03-05", "1000.00", "ingreso")  # ingreso no cuenta
    _tx(cliente, cuenta, "2026-03-06", "-50.00", "transferencia")  # transferencia no cuenta
    _tx(cliente, cuenta, "2026-03-07", "20.00", "gasto")  # reembolso neto
    _tx(cliente, cuenta, "2026-03-09", "-8888.00", "gasto")
    x = _tx(cliente, cuenta, "2026-03-09", "-1.00", "gasto")
    cliente.delete(f"{A}/transacciones/{x['id']}")
    _tx(cliente, cuenta, "2026-04-01", "-5000.00", "gasto")  # otro mes
    c = _cal(cliente, "2026-03")
    d = {x["fecha"]: x for x in c["dias"]}
    assert c["maximo"] == "8888.00"
    assert (d["2026-03-02"]["gasto"], d["2026-03-02"]["movimientos"]) == ("400.00", 2)
    assert d["2026-03-02"]["nivel"] == 1 and d["2026-03-03"]["nivel"] == 1  # ceil(4*100/8888)
    assert d["2026-03-05"]["nivel"] == 1 and d["2026-03-09"]["nivel"] == 4
    assert d["2026-03-06"]["gasto"] == "0.00" and d["2026-03-06"]["nivel"] == 0
    assert (d["2026-03-07"]["gasto"], d["2026-03-07"]["nivel"]) == ("-20.00", 0)
    assert d["2026-03-09"]["gasto"] == "8888.00" and d["2026-03-09"]["movimientos"] == 1
    assert "2026-04-01" not in d and "2026-02-28" not in d
    # niveles y semana contra el cálculo independiente en Decimal
    for x in c["dias"]:
        g = Decimal(x["gasto"])
        esperado = 0 if g <= 0 else math.ceil(4 * g / Decimal(c["maximo"]))
        assert x["nivel"] == int(esperado), x
        assert x["semana"] == (date.fromisoformat(x["fecha"]).day + date(2026, 3, 1).weekday() - 1) // 7 + 1


def test_calendario_solo_reembolsos_maximo_cero(cliente, cuenta):
    _tx(cliente, cuenta, "2026-03-07", "20.00", "gasto")
    c = _cal(cliente, "2026-03")
    assert c["maximo"] == "0.00" and all(x["nivel"] == 0 for x in c["dias"])


def test_calendario_parametros_y_aislamiento(cliente, cliente_b, cuenta):
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto")
    assert cliente_b.get(f"{A}/graficos/calendario", params={"mes": "2026-03"}).json()["maximo"] == "0.00"
    for mes in ("2026-13", "marzo", "0001-01", "9999-12"):
        r = cliente.get(f"{A}/graficos/calendario", params={"mes": mes})
        assert r.status_code == 422 and r.headers["content-type"].startswith("application/problem+json")
    assert cliente.get(f"{A}/graficos/calendario").json()["mes"] == servicio.mes_actual().strftime("%Y-%m")
    assert cliente.get(f"{A}/graficos/calendario", params={"mes": "2026-03"}).headers["cache-control"] == "no-store"


def test_nuevos_datos_aislados_por_usuario(cliente, cliente_b, cuenta):
    cats = _categorias(cliente)
    _tx(cliente, cuenta, "2026-03-02", "-100.00", "gasto", categoria=cats["Salud"]["id"])
    cliente.put(f"{A}/presupuestos/{cats['Salud']['id']}/2026-03", json={"importe": "50.00"})
    d = _dash(cliente_b, "2026-03")
    assert d["presupuesto_total"] is None and d["distribucion"] == {"partes": [], "excluidas": 0}
    assert d["clasificacion"]["clasificables"] == 0
    ev = cliente_b.get(f"{A}/graficos/evolucion", params={"desde": "2026-03", "hasta": "2026-03"}).json()
    assert ev["promedios"] is None
