"""Reglas de consejos con casos límite (arquitectura §7). Funciones puras, sin base de datos."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from app.modulos.consejos import reglas as R
from app.modulos.ia import plantillas
from app.umbrales import umbrales_por_defecto

U = umbrales_por_defecto()
MES = date(2026, 10, 1)
BASE_MESES = [date(2026, 7, 1), date(2026, 8, 1), date(2026, 9, 1)]


def exceso(gasto, previos, base=None):
    if base is None:
        base = [(m, {"c1": D(g)}) for m, g in zip(BASE_MESES, previos, strict=True)]
    return R.evaluar_exceso(MES, {"c1": D(gasto)}, base, {"c1": "Mercado"},
                            {"c1": ["t1", "t2"]}, {"c1": 2}, U)


# -- exceso_categoria -------------------------------------------------------------------------
def test_exceso_exactamente_en_el_umbral_se_detecta():
    # promedio 100000; 120 % = 120000; diferencia 20000 < 50000 -> no. Con promedio 250000:
    # 300000 = 120 % y diferencia 50000: ambos justo en el umbral
    [h] = exceso("300000.00", ["250000", "250000", "250000"])
    v = {x["clave"]: x["valor"] for x in h.evidencia["valores"]}
    assert (v["gasto"], v["promedio"], v["diferencia"], v["razon_pct"]) == (
        "300000.00", "250000.00", "50000.00", "120.0")
    assert h.evidencia["transacciones"] == ["t1", "t2"] and h.clave == "c1"
    assert h.evidencia["periodo"] == "2026-10"
    assert h.evidencia["periodo_base"] == ["2026-07", "2026-08", "2026-09"]


def test_exceso_un_centavo_por_debajo_no_se_detecta():
    assert exceso("299999.99", ["250000", "250000", "250000"]) == []


def test_exceso_razon_cumplida_pero_diferencia_corta():
    # 120 % de 100000 = 120000, diferencia 20000 < 50000
    assert exceso("120000.00", ["100000", "100000", "100000"]) == []


def test_exceso_diferencia_cumplida_pero_razon_corta():
    # promedio 1000000, +50000 = 105 % < 120 %
    assert exceso("1050000.00", ["1000000", "1000000", "1000000"]) == []


def test_exceso_promedio_cuenta_cero_el_mes_sin_gasto_en_la_categoria():
    base = [(BASE_MESES[0], {"c1": D("300000")}), (BASE_MESES[1], {}), (BASE_MESES[2], {})]
    [h] = exceso("200000.00", None, base=base)  # promedio 100000; 200000 es 200 %, dif 100000
    assert {x["clave"]: x["valor"] for x in h.evidencia["valores"]}["promedio"] == "100000.00"


def test_exceso_sin_promedio_positivo_no_es_exceso():
    assert exceso("900000.00", ["0", "0", "0"]) == []


def test_exceso_exige_los_meses_base_con_datos():
    base = [(BASE_MESES[1], {"c1": D(100000)}), (BASE_MESES[2], {"c1": D(100000)})]
    assert exceso("900000.00", None, base=base) == []
    assert exceso("900000.00", None, base=[]) == []


def test_exceso_promedio_se_redondea_a_centavos_y_es_la_base_de_la_comparacion():
    # (100000.01 + 100000 + 100000) / 3 = 100000.0033 -> 100000.00
    [h] = exceso("200000.00", ["100000.01", "100000", "100000"])
    assert {x["clave"]: x["valor"] for x in h.evidencia["valores"]}["promedio"] == "100000.00"


# -- presupuesto_superado ---------------------------------------------------------------------
def linea(p, g, cat="c1"):
    return {"categoria_id": cat, "nombre": "Mercado", "presupuesto": D(p), "gastado": D(g)}


def test_presupuesto_igual_no_se_supera_un_centavo_si():
    assert R.evaluar_presupuesto(MES, [linea("100000.00", "100000.00")], {}, {}) == []
    [h] = R.evaluar_presupuesto(MES, [linea("100000.00", "100000.01")], {"c1": ["t"]}, {"c1": 1})
    v = {x["clave"]: x["valor"] for x in h.evidencia["valores"]}
    assert v["exceso"] == "0.01" and v["uso_pct"] == "100.0"
    assert h.evidencia["formula"] == "gasto del mes > presupuesto de la categoría"


def test_presupuesto_cero_es_sin_tope():
    assert R.evaluar_presupuesto(MES, [linea("0.00", "500.00")], {}, {}) == []


# -- recurrentes ------------------------------------------------------------------------------
def cargos(importes, inicio=date(2026, 6, 15), dias=30):
    return [R.Cargo(f"id{i}", inicio + timedelta(days=dias * i), D(x)) for i, x in enumerate(importes)]


def recurrentes(lista):
    return R.evaluar_recurrentes(MES, {"NETFLIX": lista}, U)


def test_suscripcion_tres_cargos_estables():
    [h] = recurrentes(cargos(["30000", "30000", "30000"], inicio=date(2026, 8, 12)))
    assert h.regla == "suscripcion" and h.clave == "NETFLIX"
    assert h.evidencia["transacciones"] == ["id0", "id1", "id2"]
    assert h.evidencia["intervalos_dias"] == [30, 30]
    assert h.evidencia["comercio"] == "Netflix"


def test_suscripcion_dos_cargos_no_bastan():
    assert recurrentes(cargos(["30000", "30000"], inicio=date(2026, 9, 1), dias=29)) == []


@pytest.mark.parametrize("dias,esperado", [(25, True), (35, True), (24, False), (36, False)])
def test_suscripcion_intervalos_limite(dias, esperado):
    fin = date(2026, 10, 20)
    lista = [R.Cargo("a", fin - timedelta(days=2 * dias), D(1000)), R.Cargo("b", fin - timedelta(days=dias), D(1000)),
             R.Cargo("c", fin, D(1000))]
    assert bool(recurrentes(lista)) is esperado


def test_suscripcion_tolerancia_diez_por_ciento_inclusive():
    # mediana 100000: 90000 y 110000 están exactamente a ±10 %
    [h] = recurrentes(cargos(["90000", "100000", "110000"], inicio=date(2026, 8, 12)))
    assert h.regla == "suscripcion"  # solo hay 2 previos: no alcanza para «subida»


def test_suscripcion_cargo_fuera_de_la_tolerancia():
    assert recurrentes(cargos(["90000", "100000", "110001"], inicio=date(2026, 8, 12))) == []
    lista = cargos(["100000", "100000", "89999"], inicio=date(2026, 8, 12))
    assert recurrentes(lista) == []


def test_suscripcion_el_ultimo_cargo_debe_caer_en_el_mes():
    assert recurrentes(cargos(["30000"] * 3, inicio=date(2026, 7, 5))) == []  # termina en septiembre


def test_suscripcion_ignora_cargos_viejos_inestables_y_usa_el_tramo_final():
    lista = cargos(["500000", "30000", "30000", "30000"], inicio=date(2026, 7, 5))
    [h] = recurrentes(lista)
    assert h.evidencia["transacciones"] == ["id1", "id2", "id3"]


def test_cargos_el_mismo_dia_rompen_la_cadena():
    base = date(2026, 10, 3)
    assert recurrentes([R.Cargo("a", base, D(1000)), R.Cargo("b", base, D(1000)),
                        R.Cargo("c", base, D(1000))]) == []


def test_subida_recurrente_exacto_en_el_umbral():
    # previos 100000 x3; último 110000 = +10 % exacto
    [h] = recurrentes(cargos(["100000", "100000", "100000", "110000"], inicio=date(2026, 7, 5)))
    v = {x["clave"]: x["valor"] for x in h.evidencia["valores"]}
    assert h.regla == "subida_recurrente"
    assert (v["mediana"], v["ultimo"], v["aumento_pct"], v["n_previos"]) == (
        "100000.00", "110000.00", "10.0", "3")


def test_subida_recurrente_un_centavo_menos_no_es_subida_y_es_suscripcion():
    [h] = recurrentes(cargos(["100000", "100000", "100000", "109999.99"], inicio=date(2026, 7, 5)))
    assert h.regla == "suscripcion"


def test_subida_requiere_tres_previos_estables():
    assert [x.regla for x in recurrentes(cargos(["100000", "100000", "150000"], inicio=date(2026, 8, 12)))] == []
    previos_inestables = cargos(["100000", "180000", "100000", "150000"], inicio=date(2026, 7, 5))
    assert recurrentes(previos_inestables) == []


def test_subida_y_suscripcion_no_se_emiten_juntas():
    r = recurrentes(cargos(["100000"] * 3 + ["130000"], inicio=date(2026, 7, 5)))
    assert [h.regla for h in r] == ["subida_recurrente"]


def test_ultimo_cargo_mas_bajo_no_es_subida():
    [h] = recurrentes(cargos(["100000"] * 3 + ["95000"], inicio=date(2026, 7, 5)))
    assert h.regla == "suscripcion"


# -- evidencia y textos -----------------------------------------------------------------------
def test_hash_de_evidencia_ignora_nombres_pero_no_valores():
    [h] = exceso("300000.00", ["250000"] * 3)
    renombrada = {**h.evidencia, "categoria_nombre": "Otro nombre"}
    assert R.hash_evidencia(renombrada) == R.hash_evidencia(h.evidencia)
    [h2] = exceso("310000.00", ["250000"] * 3)
    assert R.hash_evidencia(h2.evidencia) != R.hash_evidencia(h.evidencia)


def hallazgos_de_cada_regla():
    return [
        exceso("300000.00", ["250000"] * 3)[0],
        R.evaluar_presupuesto(MES, [linea("100000.00", "150000.00")], {"c1": ["t"]}, {"c1": 1})[0],
        recurrentes(cargos(["100000"] * 3 + ["130000"], inicio=date(2026, 7, 5)))[0],
        recurrentes(cargos(["30000"] * 3, inicio=date(2026, 8, 12)))[0],
    ]


def test_plantilla_local_de_cada_regla_pasa_el_validador_y_usa_cifras_de_la_evidencia():
    vistas = set()
    for h in hallazgos_de_cada_regla():
        vistas.add(h.regla)
        perm = set(R.valores_marcadores(h.evidencia))
        p = plantillas.validar_plantilla(R.PLANTILLAS_LOCALES[h.regla], perm, R.OBLIGATORIOS[h.regla],
                                         U.numerales)
        texto = plantillas.renderizar(p, R.valores_marcadores(h.evidencia))
        assert "{{" not in texto
        for x in h.evidencia["valores"]:
            if x["clave"] in plantillas.marcadores(p):
                assert R.valores_marcadores(h.evidencia)[x["clave"]].replace(" ", " ") in \
                    texto.replace(" ", " ")
    assert vistas == set(R.REGLAS)


def test_hechos_cualitativos_no_llevan_cifras():
    for h in hallazgos_de_cada_regla():
        hechos = R.hechos_cualitativos(h.regla, h.evidencia)
        assert all(isinstance(v, str) and not any(c.isdigit() for c in v) for v in hechos.values())
