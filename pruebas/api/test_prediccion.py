"""Predicción del mes siguiente (§8): API, congelado, aislamiento y datos sintéticos."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.formato import sumar_meses
from app.modulos.tablero import servicio as tablero
from pruebas.api.helpers import A
from pruebas.api.helpers_ia import categorias

HOY = date(2026, 11, 15)   # mes en curso: 2026-11; siguiente: 2026-12; la historia llega a 2026-10
SIGUIENTE = "2026-12"


@pytest.fixture(autouse=True)
def fecha(monkeypatch):
    monkeypatch.setattr(tablero, "hoy", lambda: HOY)


def tx(c, cuenta, fecha_, importe, tipo=None, desc="COMPRA SINTETICA", categoria=None):
    cuerpo = {"cuenta_id": cuenta["id"], "fecha": fecha_, "importe": importe, "descripcion": desc}
    if tipo:
        cuerpo["tipo"] = tipo
    if categoria:
        cuerpo["categoria_id"] = categoria
    r = c.post(f"{A}/transacciones", json=cuerpo)
    assert r.status_code == 201, r.text
    return r.json()


def gasto_mes(c, cuenta, mes, importe, categoria=None, dia=28, desc=None):
    return tx(c, cuenta, f"{mes}-{dia:02d}", f"-{importe}", desc=desc or f"TIENDA {mes}",
              categoria=categoria)


def generar(c, mes=SIGUIENTE):
    return c.post(f"{A}/predicciones/{mes}/generar")


def leer(c, mes=SIGUIENTE):
    r = c.get(f"{A}/predicciones/{mes}")
    assert r.status_code == 200, r.text
    return r.json()


def cuatro_meses(c, cuenta, categoria):
    for mes, v in (("2026-07", "100000.00"), ("2026-08", "200000.00"), ("2026-09", "300000.00"),
                   ("2026-10", "400000.00")):
        gasto_mes(c, cuenta, mes, v, categoria)


# -- lectura y generación ------------------------------------------------------------------------
def test_sin_generar_y_sin_datos(cliente, cuenta):
    r = leer(cliente)
    assert (r["estado"], r["generable"], r["total"], r["categorias"]) == ("sin_generar", True, None, [])
    g = generar(cliente)
    assert g.status_code == 200
    j = g.json()
    assert j["estado"] == "vigente" and j["categorias"] == []
    t = j["total"]
    assert (t["metodo"], t["valor"], t["minimo"], t["maximo"], t["meses_historia"]) == (
        "sin_datos", None, None, None, 0)
    assert [a["codigo"] for a in t["advertencias"]] == ["sin_historia"]


def test_valores_exactos_con_cuatro_meses_y_dinero_como_cadena(cliente, cuenta):
    cats = categorias(cliente)
    cuatro_meses(cliente, cuenta, cats["Alimentación"])
    j = generar(cliente).json()
    t, (c,) = j["total"], j["categorias"]
    assert c["categoria_nombre"] == "Alimentación" and c["ambito"] == "categoria"
    for f in (t, c):
        assert f["valor"] == "300000.00" and f["meses_historia"] == 4
        assert (f["minimo"], f["maximo"]) == ("100000.00", "500000.00")
        assert (f["mae_modelo"], f["mae_base"]) == ("200000.00", "200000.00")
    assert (t["metodo"], c["metodo"]) == ("suma_categorias", "recurrentes_promedio")
    assert c["detalle"]["n_errores"] == 1 and c["detalle"]["recurrentes"] == []
    assert t["advertencias"] == []  # último movimiento el día 28: a 3 días de fin de mes
    assert j["moneda"] == "COP" and j["generada_en"]


def test_el_total_es_la_suma_de_categorias_incluida_sin_categoria(cliente, cuenta):
    cats = categorias(cliente)
    for mes in ("2026-08", "2026-09", "2026-10"):
        gasto_mes(cliente, cuenta, mes, "100000.50", cats["Salud"])
        gasto_mes(cliente, cuenta, mes, "50000.25", None, desc=f"OTRO {mes}")
    j = generar(cliente).json()
    nombres = [c["categoria_nombre"] for c in j["categorias"]]
    assert nombres == ["Salud", "Sin categoría"]
    assert [c["ambito"] for c in j["categorias"]] == ["categoria", "sin_categoria"]
    assert j["categorias"][1]["categoria_id"] is None
    assert sum(Decimal(c["valor"]) for c in j["categorias"]) == Decimal(j["total"]["valor"]) == Decimal("150000.75")
    assert leer(cliente) == j  # lo guardado es lo generado


def test_mes_con_ingreso_sin_gasto_vale_cero_en_la_serie(cliente, cuenta):
    cats = categorias(cliente)
    gasto_mes(cliente, cuenta, "2026-08", "300000.00", cats["Salud"])
    tx(cliente, cuenta, "2026-09-02", "1000.00", "ingreso", "SUELDO")
    tx(cliente, cuenta, "2026-10-02", "1000.00", "ingreso", "SUELDO")
    j = generar(cliente).json()
    assert j["total"]["meses_historia"] == 3
    assert j["categorias"][0]["valor"] == "100000.00"  # 300000 / 3 (los meses sin gasto valen cero)


def test_transferencias_y_anuladas_no_cuentan_y_un_mes_solo_de_transferencias_no_es_historia(cliente, cuenta):
    cats = categorias(cliente)
    cuatro_meses(cliente, cuenta, cats["Salud"])
    tx(cliente, cuenta, "2026-10-10", "-999999.00", "transferencia", "PAGO TARJETA")
    tx(cliente, cuenta, "2026-06-10", "-999999.00", "transferencia", "PAGO TARJETA")  # mes solo de transferencias
    anulada = gasto_mes(cliente, cuenta, "2026-10", "777777.00", cats["Salud"], dia=3, desc="ERROR")
    assert cliente.delete(f"{A}/transacciones/{anulada['id']}").status_code in (200, 204)
    j = generar(cliente).json()
    assert j["total"]["meses_historia"] == 4 and j["total"]["valor"] == "300000.00"
    assert j["total"]["advertencias"] == []  # junio (solo transferencias) queda antes de la historia


def test_aviso_de_meses_sin_datos_y_de_ultimo_mes_incompleto(cliente, cuenta):
    cats = categorias(cliente)
    gasto_mes(cliente, cuenta, "2026-07", "100.00", cats["Salud"])
    gasto_mes(cliente, cuenta, "2026-09", "100.00", cats["Salud"])
    gasto_mes(cliente, cuenta, "2026-10", "100.00", cats["Salud"], dia=12)
    av = {a["codigo"]: a for a in generar(cliente).json()["total"]["advertencias"]}
    assert set(av) == {"meses_sin_datos", "ultimo_mes_incompleto"}
    assert av["meses_sin_datos"]["meses"] == ["2026-08"]


def test_historia_insuficiente_avisa(cliente, cuenta):
    cats = categorias(cliente)
    gasto_mes(cliente, cuenta, "2026-09", "100000.00", cats["Salud"])
    gasto_mes(cliente, cuenta, "2026-10", "300000.00", cats["Salud"])
    t = generar(cliente).json()["total"]
    assert [a["codigo"] for a in t["advertencias"]] == ["historia_insuficiente"]
    assert (t["valor"], t["minimo"], t["maximo"]) == ("200000.00", "100000.00", "300000.00")
    assert t["mae_modelo"] is None and t["mae_base"] is None


def test_la_historia_se_limita_a_24_meses(cliente, cuenta):
    cats = categorias(cliente)
    m = date(2024, 9, 1)
    while m <= date(2026, 10, 1):  # 26 meses
        gasto_mes(cliente, cuenta, f"{m.year}-{m.month:02d}", "1000.00", cats["Salud"])
        m = sumar_meses(m, 1)
    j = generar(cliente).json()
    assert j["total"]["meses_historia"] == 24 and j["total"]["valor"] == "1000.00"


def test_recurrente_se_detecta_y_se_muestra(cliente, cuenta):
    cats = categorias(cliente)
    for mes in ("2026-07", "2026-08", "2026-09", "2026-10"):
        gasto_mes(cliente, cuenta, mes, "20000.00", cats["Entretenimiento"], dia=5, desc="NETFLIX.COM")
        gasto_mes(cliente, cuenta, mes, "100000.00", cats["Entretenimiento"], dia=20)
    c = generar(cliente).json()["categorias"][0]
    assert c["valor"] == "120000.00"
    assert c["detalle"]["recurrentes"][0]["valor"] == "20000.00"
    assert c["detalle"]["resto"] == "100000.00"


# -- solo el mes siguiente; regeneración; congelado ------------------------------------------------
@pytest.mark.parametrize("mes", ["2026-11", "2026-10", "2027-01", "2026-12-01"])
def test_solo_se_genera_el_mes_siguiente(cliente, cuenta, mes):
    r = generar(cliente, mes)
    assert r.status_code in (409, 422)
    if r.status_code == 409:
        assert r.json()["codigo"] == "mes_no_permitido"
    n = cliente.get(f"{A}/predicciones/{mes}")
    if n.status_code == 200:
        assert n.json()["estado"] == "sin_generar"


def test_mes_invalido(cliente):
    assert cliente.get(f"{A}/predicciones/2026-13").status_code == 422
    assert cliente.post(f"{A}/predicciones/1999-12/generar").status_code == 422


def test_el_mes_siguiente_se_regenera_hasta_que_empieza_y_despues_queda_congelado(cliente, cuenta, monkeypatch):
    cats = categorias(cliente)
    cuatro_meses(cliente, cuenta, cats["Salud"])
    primera = generar(cliente).json()
    assert primera["estado"] == "vigente" and primera["total"]["valor"] == "300000.00"
    # un movimiento nuevo en la historia deja la predicción desactualizada
    gasto_mes(cliente, cuenta, "2026-10", "300000.00", cats["Salud"], dia=29, desc="EXTRA")
    assert leer(cliente)["estado"] == "desactualizado"
    # regenerar la reemplaza (sin duplicar filas)
    segunda = generar(cliente).json()
    assert segunda["estado"] == "vigente" and segunda["total"]["valor"] != primera["total"]["valor"]
    assert len(segunda["categorias"]) == 1
    # el mes empieza: congelado, ya no se genera y los cambios posteriores no la tocan
    monkeypatch.setattr(tablero, "hoy", lambda: date(2026, 12, 3))
    gasto_mes(cliente, cuenta, "2026-11", "5000000.00", cats["Salud"], dia=20)
    congelada = leer(cliente)
    assert congelada["estado"] == "congelado" and congelada["generable"] is False
    assert congelada["total"] == segunda["total"]
    r = generar(cliente)
    assert r.status_code == 409 and r.json()["codigo"] == "mes_no_permitido"
    assert leer(cliente)["total"] == segunda["total"]


def test_real_frente_a_previsto_solo_con_meses_congelados(cliente, cuenta, monkeypatch):
    cats = categorias(cliente)
    cuatro_meses(cliente, cuenta, cats["Salud"])
    previsto = generar(cliente).json()["total"]
    params = {"desde": "2026-10", "hasta": "2026-12"}
    antes = cliente.get(f"{A}/graficos/real-vs-previsto", params=params).json()
    assert antes["previsto_estado"] == "no_disponible"
    assert [m["previsto"] for m in antes["meses"]] == [None, None, None]
    monkeypatch.setattr(tablero, "hoy", lambda: date(2026, 12, 3))
    gasto_mes(cliente, cuenta, "2026-12", "250000.00", cats["Salud"], dia=2)
    despues = cliente.get(f"{A}/graficos/real-vs-previsto", params=params).json()
    assert despues["previsto_estado"] == "disponible"
    dic = despues["meses"][2]
    assert (dic["mes"], dic["real"], dic["parcial"]) == ("2026-12", "250000.00", True)
    assert (dic["previsto"], dic["previsto_minimo"], dic["previsto_maximo"]) == (
        previsto["valor"], previsto["minimo"], previsto["maximo"])
    assert despues["meses"][1]["previsto"] is None  # noviembre: nunca se generó


# -- aislamiento ----------------------------------------------------------------------------------
def test_aislamiento_entre_usuarios(cliente, cliente_b, cuenta):
    cats = categorias(cliente)
    cuatro_meses(cliente, cuenta, cats["Salud"])
    generar(cliente)
    b = leer(cliente_b)
    assert (b["estado"], b["total"], b["categorias"]) == ("sin_generar", None, [])
    gb = generar(cliente_b).json()
    assert gb["total"]["metodo"] == "sin_datos" and gb["categorias"] == []
    a = leer(cliente)
    assert a["total"]["valor"] == "300000.00" and a["estado"] == "vigente"
    ra = cliente_b.get(f"{A}/graficos/real-vs-previsto", params={"desde": "2026-10", "hasta": "2026-12"})
    assert ra.json()["previsto_estado"] == "no_disponible"


def test_filas_guardadas_comparten_hash_y_regenerar_sin_cambios_lo_conserva(cliente, cuenta, motor_prop):
    cats = categorias(cliente)
    cuatro_meses(cliente, cuenta, cats["Salud"])
    generar(cliente)

    def hashes():
        with motor_prop.connect() as c:
            return [r[0] for r in c.execute(text("SELECT datos_hash FROM predicciones"))]
    h1 = hashes()
    assert len(h1) == 2 and len(set(h1)) == 1 and len(h1[0]) == 64
    generar(cliente)
    assert hashes() == h1
    gasto_mes(cliente, cuenta, "2026-10", "1.00", cats["Salud"], dia=27, desc="UNO")
    generar(cliente)
    assert hashes()[0] != h1[0]


def reembolso(c, cuenta, mes, importe, categoria=None, dia=15):
    return tx(c, cuenta, f"{mes}-{dia:02d}", importe, "gasto", f"DEVOLUCION {mes}", categoria)


@pytest.mark.parametrize("meses_", [("2026-09", "2026-10"), ("2026-07", "2026-08", "2026-09", "2026-10")])
def test_reembolsos_netos_no_rompen_la_generacion(cliente, cuenta, meses_):
    cats = categorias(cliente)
    for m in meses_:
        reembolso(cliente, cuenta, m, "50000.00", cats["Salud"], dia=28)  # gasto neto negativo
        gasto_mes(cliente, cuenta, m, "100000.00", cats["Transporte"])
    r = generar(cliente)
    assert r.status_code == 200, r.text
    j = r.json()
    por = {c["categoria_nombre"]: c for c in j["categorias"]}
    assert por["Salud"]["valor"] == "0.00" and por["Transporte"]["valor"] == "100000.00"
    assert j["total"]["valor"] == "100000.00"
    for f in (j["total"], *j["categorias"]):
        assert Decimal(f["minimo"]) <= Decimal(f["valor"]) <= Decimal(f["maximo"])
        assert Decimal(f["minimo"]) >= 0


def test_mes_solo_con_reembolsos_genera_en_cero(cliente, cuenta):
    cats = categorias(cliente)
    reembolso(cliente, cuenta, "2026-10", "30000.00", cats["Salud"], dia=28)
    j = generar(cliente).json()
    assert j["total"]["valor"] == "0.00" and j["total"]["minimo"] == "0.00"
    assert Decimal(j["total"]["maximo"]) >= 0


@pytest.mark.parametrize("mes", ["2026-3", "2026-03-", "2026-003", "+2026-3", " 2026-03"])
def test_mes_exige_formato_exacto(cliente, mes):
    assert cliente.get(f"{A}/predicciones/{mes}").status_code in (404, 422)
    assert cliente.get(f"{A}/dashboard", params={"mes": mes}).status_code == 422
