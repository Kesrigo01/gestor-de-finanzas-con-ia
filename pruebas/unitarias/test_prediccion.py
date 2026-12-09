"""Predicción (§8): métodos, recurrentes, selección por MAE, percentil y rango. Sin base de datos."""

from datetime import date
from decimal import Decimal

import pytest

from app.formato import sumar_meses
from app.modulos.prediccion import metodos as M

D = Decimal
INICIO = date(2025, 1, 1)


def meses(n: int) -> list[date]:
    return [sumar_meses(INICIO, i) for i in range(n)]


def datos(series: dict, cargos=None) -> M.Datos:
    n = len(next(iter(series.values())))
    return M.Datos(meses(n), {c: [D(v) for v in s] for c, s in series.items()}, cargos or [])


def cargo(comercio, mes_idx, dia, importe, cat="A"):
    return M.Cargo(comercio, sumar_meses(INICIO, mes_idx).replace(day=dia), D(importe), cat)


# -- límites de historia ------------------------------------------------------------------------
def test_cero_meses_sin_prediccion():
    r = M.calcular(M.Datos([], {}))
    assert r.meses_historia == 0 and r.total.metodo == M.SIN_DATOS
    assert r.total.valor is None and r.total.minimo is None and r.categorias == {}
    assert [a["codigo"] for a in M.advertencias([], date(2026, 11, 1), None)] == ["sin_historia"]


@pytest.mark.parametrize("n", [1, 2])
def test_uno_o_dos_meses_promedio_simple_con_rango_minimo_maximo_ampliado(n):
    serie = ["100", "300"][:n]
    r = M.calcular(datos({"A": serie}))
    f = r.categorias["A"]
    promedio = sum(D(x) for x in serie) / n
    assert f.metodo == M.BASE and f.valor == M.q2(promedio)
    assert f.minimo == M.q2(min(min(D(x) for x in serie), promedio * D("0.7")))
    assert f.maximo == M.q2(max(max(D(x) for x in serie), promedio * D("1.3")))
    assert f.mae_modelo is None and f.mae_base is None
    assert r.total.valor == f.valor and r.total.metodo == M.SUMA and r.total.mae_modelo is None
    codigos = [a["codigo"] for a in M.advertencias(meses(n), sumar_meses(INICIO, n - 1), date(2025, 1, 31))]
    assert "historia_insuficiente" in codigos


def test_un_mes_rango_amplia_al_menos_30_por_ciento():
    f = M.calcular(datos({"A": ["1000"]})).categorias["A"]
    assert (f.valor, f.minimo, f.maximo) == (D("1000.00"), D("700.00"), D("1300.00"))


def test_tres_meses_sin_errores_rango_mayor_entre_15_por_ciento_y_semirrango():
    r = M.calcular(datos({"A": ["100", "200", "300"]}))
    f = r.categorias["A"]
    assert f.metodo == M.PRINCIPAL and f.valor == D("200.00") and f.n_errores == 0
    assert (f.minimo, f.maximo) == (D("100.00"), D("300.00"))  # (300-100)/2 = 100 > 15 % de 200
    assert f.mae_modelo is None and f.mae_base is None
    plano = M.calcular(datos({"A": ["1000", "1000", "1000"]})).categorias["A"]
    assert (plano.minimo, plano.maximo) == (D("850.00"), D("1150.00"))  # 15 %
    assert "historia_insuficiente" not in [a["codigo"] for a in M.advertencias(
        meses(3), sumar_meses(INICIO, 2), date(2025, 3, 30))]


def test_cuatro_meses_un_error_rango_por_el_maximo_de_errores():
    r = M.calcular(datos({"A": ["100", "200", "300", "400"]}))
    f = r.categorias["A"]
    # con los 3 primeros: promedio 200; real 400 → error 200. Final: promedio de los 3 últimos = 300
    assert f.valor == D("300.00") and f.n_errores == 1
    assert (f.mae_modelo, f.mae_base) == (D("200.00"), D("200.00"))
    assert (f.minimo, f.maximo) == (D("100.00"), D("500.00"))
    assert r.total.valor == D("300.00") and (r.total.minimo, r.total.maximo) == (D("100.00"), D("500.00"))


def test_once_meses_usa_el_metodo_principal_sin_suavizado():
    serie = [str(100 * i) for i in range(1, 12)]
    f = M.calcular(datos({"A": serie})).categorias["A"]
    assert f.metodo == M.PRINCIPAL and f.n_errores == 8 and f.alfa is None


def test_doce_meses_el_suavizado_compite_y_gana_con_tendencia():
    serie = [D(100 * i) for i in range(1, 13)]
    f = M.calcular(datos({"A": serie})).categorias["A"]
    esperado, alfa = M.suavizado(serie)
    assert f.metodo == M.SUAVIZADO and f.alfa == alfa == D("0.9") and f.valor == esperado
    assert f.mae_modelo < f.mae_base and f.n_errores == 9


def test_doce_meses_constantes_empatan_y_gana_la_base():
    f = M.calcular(datos({"A": ["500"] * 12})).categorias["A"]
    assert f.metodo == M.BASE and f.valor == D("500.00")
    assert f.mae_modelo == f.mae_base == D("0.00")
    assert (f.minimo, f.maximo) == (D("500.00"), D("500.00"))


def test_veinticuatro_meses_y_nada_de_float():
    serie = [D(1000 + (i * 37) % 11) for i in range(24)]
    r = M.calcular(datos({"A": serie}))
    for f in (r.total, r.categorias["A"]):
        for v in (f.valor, f.minimo, f.maximo, f.mae_modelo, f.mae_base):
            assert isinstance(v, D) and v == v.quantize(D("0.01"))
    assert r.meses_historia == 24


# -- suavizado ---------------------------------------------------------------------------------
def test_alfa_se_elige_solo_con_los_datos_de_entrenamiento():
    entrenamiento = [D(x) for x in (100, 130, 90, 160, 120, 150)]
    alfa = M.elegir_alfa(entrenamiento)
    assert M.suavizado(entrenamiento)[1] == alfa  # el alfa sale solo de la serie recibida
    assert alfa in M.ALFAS and all(a == a.quantize(D("0.1")) for a in M.ALFAS)
    assert (M.ALFAS[0], M.ALFAS[-1], len(M.ALFAS)) == (D("0.1"), D("0.9"), 9)


def test_alfa_constante_prefiere_el_menor():
    assert M.elegir_alfa([D(5)] * 6) == D("0.1")


def test_el_origen_movil_no_ve_el_futuro():
    base = [D(x) for x in (100, 120, 90, 110, 130, 100, 95, 105, 115, 125, 135, 145)]
    cambiado = base[:-1] + [D(9999)]
    a, b = M.calcular(datos({"A": base})), M.calcular(datos({"A": cambiado}))
    # cambiar el último mes real solo altera el último error: los demás orígenes no lo ven
    fa, fb = a.categorias["A"], b.categorias["A"]
    assert fa.n_errores == fb.n_errores == 9
    assert fa.mae_base != fb.mae_base
    errores = [abs(M.q2(M.promedio(base[:k])) - base[k]) for k in range(3, 12)]
    assert fa.mae_base == M.mae(errores)
    errores_b = errores[:-1] + [abs(M.q2(M.promedio(base[:11])) - 9999)]
    assert fb.mae_base == M.mae(errores_b)


# -- selección, percentil, empates ---------------------------------------------------------------
def test_seleccion_menor_mae_y_empate_para_la_base():
    maes = {M.BASE: D("10.00"), M.PRINCIPAL: D("8.00"), M.SUAVIZADO: D("9.00")}
    assert M.seleccionar(maes, 9, M.PRINCIPAL) == M.PRINCIPAL
    assert M.seleccionar({**maes, M.SUAVIZADO: D("7.00")}, 9, M.PRINCIPAL) == M.SUAVIZADO
    assert M.seleccionar({M.BASE: D("5.00"), M.PRINCIPAL: D("5.00"), M.SUAVIZADO: D("5.00")}, 9,
                         M.PRINCIPAL) == M.BASE
    assert M.seleccionar({M.BASE: D("9.00"), M.PRINCIPAL: D("5.00"), M.SUAVIZADO: D("5.00")}, 9,
                         M.PRINCIPAL) == M.PRINCIPAL  # empate sin base: gana el más simple


def test_con_menos_de_seis_errores_no_se_elige_el_estadistico():
    maes = {M.BASE: D("10.00"), M.PRINCIPAL: D("8.00"), M.SUAVIZADO: D("1.00")}
    assert M.seleccionar(maes, 5, M.PRINCIPAL) == M.PRINCIPAL
    assert M.seleccionar(maes, 6, M.PRINCIPAL) == M.SUAVIZADO


def test_percentil_80_usa_la_posicion_techo_de_08n():
    e = [D(i) for i in range(1, 11)]
    assert M.percentil_80(e) == D(8)                       # ceil(8.0) = 8
    assert M.percentil_80([D(i) for i in range(1, 8)]) == D(6)   # ceil(5.6) = 6
    assert M.percentil_80([D(5), D(1), D(3), D(2), D(4), D(9)]) == D(5)  # ceil(4.8) = 5, ordena
    assert M.percentil_80([D(7)]) == D(7)


def test_rango_con_seis_errores_usa_percentil_y_con_menos_el_maximo():
    serie = [D(100)] * 10
    seis = [D(10), D(20), D(30), D(40), D(50), D(60)]
    assert M.rango(D(1000), seis, serie) == (D("950.00"), D("1050.00"))  # ceil(4.8)=5 → 50
    assert M.rango(D(1000), [D(10), D(70), D(30), D(20), D(40)], serie) == (D("930.00"), D("1070.00"))  # máximo de 5, no P80
    assert M.rango(D(30), seis, serie) == (D("0.00"), D("80.00"))  # nunca negativo


# -- recurrentes ---------------------------------------------------------------------------------
def test_recurrente_se_suma_como_mediana_y_sale_del_resto():
    # Netflix el día 5 de los meses 1, 2, 3 (28 y 31 días entre cargos) + 100 000 en otras compras
    series = {"A": ["100000", "120000", "120000", "120000"]}
    cargos = [cargo("NETFLIX", i, 5, "20000") for i in (1, 2, 3)]
    r, excl = M.recurrentes(datos(series, cargos), 4, M.Reglas())
    assert [(x.comercio, x.categoria, x.valor) for x in r] == [("NETFLIX", "A", D("20000.00"))]
    assert excl == {"A": D(60000)}
    f = M.calcular(datos(series, cargos)).categorias["A"]
    assert f.valor == D("120000.00") and f.recurrentes == [{"comercio": "NETFLIX", "valor": "20000.00"}]
    assert f.resto == D("100000.00")


def test_recurrente_usa_la_mediana_y_tolera_diez_por_ciento():
    cargos = [cargo("GYM", 1, 3, "50000"), cargo("GYM", 2, 3, "54000"), cargo("GYM", 3, 3, "52000")]
    r, _ = M.recurrentes(datos({"A": ["1", "2", "3", "4"]}, cargos), 4, M.Reglas())
    assert r[0].valor == D("52000.00")  # mediana
    fuera = cargos[:2] + [cargo("GYM", 3, 3, "62000")]  # 62000 frente a 54000: > 10 %
    assert M.recurrentes(datos({"A": ["1", "2", "3", "4"]}, fuera), 4, M.Reglas())[0] == []


@pytest.mark.parametrize("dias", [(1, 20), (1, 40)])
def test_no_es_recurrente_si_la_separacion_no_es_de_25_a_35_dias(dias):
    cargos = [cargo("X", 1, 5, "1000"), cargo("X", 2, 5 if dias[1] == 40 else 25, "1000"),
              cargo("X", 3, 20 if dias[1] == 20 else 15, "1000")]
    # (5 feb → 25 mar = 48 días) y (feb 5 → mar 5 → abr 15 = 41 días) quedan fuera de 25–35
    assert M.recurrentes(datos({"A": ["1", "2", "3", "4"]}, cargos), 4, M.Reglas())[0] == []


def test_no_es_recurrente_con_menos_de_tres_cargos_o_fuera_de_los_tres_ultimos_meses():
    dos = [cargo("X", 2, 5, "1000"), cargo("X", 3, 5, "1000")]
    assert M.recurrentes(datos({"A": ["1"] * 5}, dos), 5, M.Reglas())[0] == []
    viejos = [cargo("X", i, 5, "1000") for i in (0, 1, 2)]  # los 3 últimos meses son 2, 3, 4
    assert M.recurrentes(datos({"A": ["1"] * 5}, viejos), 5, M.Reglas())[0] == []


def test_recurrentes_se_detectan_solo_con_el_entrenamiento():
    cargos = [cargo("X", i, 5, "1000") for i in (1, 2, 3)]
    d = datos({"A": ["1"] * 5}, cargos)
    assert M.recurrentes(d, 3, M.Reglas())[0] == []         # con 3 meses aún no hay tres cargos
    assert len(M.recurrentes(d, 4, M.Reglas())[0]) == 1


def test_valor_minimo_cero_si_los_recurrentes_superan_lo_gastado():
    cargos = [cargo("X", i, 5, "1000") for i in (1, 2, 3)]
    f = M.calcular(datos({"A": ["0", "0", "0", "0"]}, cargos)).categorias
    assert f == {}  # sin gasto en la categoría no hay fila
    f = M.calcular(datos({"A": ["0", "0", "0", "1000"]}, cargos)).categorias["A"]
    assert f.valor >= 0 and f.minimo >= 0


# -- total y categorías -------------------------------------------------------------------------
def test_el_rango_del_total_sale_de_los_errores_del_total_no_de_la_suma_de_rangos():
    a, b = ["100", "200", "100", "200", "100"], ["200", "100", "200", "100", "200"]
    r = M.calcular(datos({"A": a, "B": b}))
    assert r.total.valor == sum(f.valor for f in r.categorias.values())
    assert (r.total.minimo, r.total.maximo) == (r.total.valor, r.total.valor)  # el total es constante
    assert all(f.minimo < f.valor < f.maximo for f in r.categorias.values())
    assert r.total.mae_modelo == D("0.00") and r.total.mae_base == D("0.00")


def test_sin_categoria_cuenta_en_el_total():
    r = M.calcular(datos({"A": ["100", "100", "100"], None: ["50", "50", "50"]}))
    assert r.total.valor == D("150.00") and set(r.categorias) == {"A", None}


def test_meses_con_ingreso_pero_sin_gasto_valen_cero_y_bajan_el_promedio():
    f = M.calcular(datos({"A": ["300", "0", "0"]})).categorias["A"]
    assert f.valor == D("100.00")


def test_categoria_siempre_en_cero_no_genera_fila():
    r = M.calcular(datos({"A": ["0", "0", "0"], "B": ["10", "10", "10"]}))
    assert list(r.categorias) == ["B"]


# -- avisos --------------------------------------------------------------------------------------
def test_aviso_de_meses_sin_datos_excluidos():
    ms = [date(2026, 1, 1), date(2026, 2, 1), date(2026, 5, 1)]
    av = M.advertencias(ms, date(2026, 6, 1), date(2026, 5, 31))
    sin = next(a for a in av if a["codigo"] == "meses_sin_datos")
    assert sin["meses"] == ["2026-03", "2026-04", "2026-06"]


def test_aviso_si_el_ultimo_mes_termina_mas_de_cinco_dias_antes_de_fin_de_mes():
    ms = [date(2026, 8, 1), date(2026, 9, 1), date(2026, 10, 1)]
    def codigos(ultima):
        return [a["codigo"] for a in M.advertencias(ms, date(2026, 10, 1), ultima)]
    assert "ultimo_mes_incompleto" not in codigos(date(2026, 10, 31))
    assert "ultimo_mes_incompleto" not in codigos(date(2026, 10, 26))  # 5 días antes: no avisa
    assert "ultimo_mes_incompleto" in codigos(date(2026, 10, 25))      # 6 días antes: avisa
    assert "ultimo_mes_incompleto" in codigos(date(2026, 10, 3))


# -- reembolsos: gasto neto negativo -----------------------------------------------------------
def _coherente(f):
    assert f.valor >= 0 and 0 <= f.minimo <= f.valor <= f.maximo, f


@pytest.mark.parametrize("n", [1, 2])
def test_reembolsos_con_menos_de_tres_meses_no_dan_valores_negativos(n):
    r = M.calcular(datos({"A": ["-50", "-30"][:n], "B": ["100", "100"][:n]}))
    assert r.categorias["A"].valor == D("0.00")
    _coherente(r.categorias["A"])
    assert r.total.valor == r.categorias["B"].valor == D("100.00")  # suma de categorías ya recortadas
    _coherente(r.total)


def test_mes_solo_con_reembolsos_y_total_negativo():
    r = M.calcular(datos({"A": ["-50", "-30"]}))
    assert r.total.valor == D("0.00")
    _coherente(r.total)
    _coherente(r.categorias["A"])


@pytest.mark.parametrize("n", [3, 4, 9, 12])
def test_reembolsos_con_tres_o_mas_meses_coherentes_y_gana_base_recortada(n):
    serie = [str(-10 * (i + 1)) for i in range(n)]
    r = M.calcular(datos({"A": serie, "B": ["100"] * n}))
    for f in (*r.categorias.values(), r.total):
        _coherente(f)
        assert f.mae_base is None or f.mae_base >= 0
    assert r.categorias["A"].valor == D("0.00")
    assert r.total.valor == D("100.00")


def test_recortar_la_base_cambia_su_mae_con_la_misma_vara():
    # la base se recorta a 0 como cualquier predicción: error = |0 - real| = 10, no |-20 - real|
    r = M.calcular(datos({"A": ["-10", "-10", "-10", "-10"]}))
    assert r.categorias["A"].mae_base == D("10.00")


def test_un_reembolso_ajeno_no_anula_el_recurrente_ni_se_expone_negativo():
    series = {"A": ["0", "0", "0", "0"]}
    series["A"] = ["-100000", "-100000", "-100000", "-100000"]
    cargos = [cargo("NETFLIX", i, 5, "20000") for i in (1, 2, 3)]
    f = M.calcular(datos(series, cargos)).categorias["A"]
    assert f.metodo == M.PRINCIPAL and f.valor == D("20000.00") and f.resto == D("0.00")
    _coherente(f)


def test_ids_de_cargos_ordenan_por_fecha_con_mas_de_diez_cargos():
    cargos = [cargo("X", 3, 2, "1000"), cargo("X", 3, 3, "1000"), cargo("X", 3, 4, "1000")]
    cargos += [cargo("X", 3, 5, "1000")] * 8  # más de 10 cargos del mismo comercio el mismo mes
    r, _ = M.recurrentes(datos({"A": ["1"] * 5}, cargos), 5, M.Reglas())
    assert r == []  # no hay cadena de 25–35 días; el orden no revienta
