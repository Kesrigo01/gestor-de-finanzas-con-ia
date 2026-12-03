"""Saneador (arquitectura §9): lo que sale hacia la IA. Datos sintéticos."""

import pytest

from app.modulos.ia.saneador import MAX_CARACTERES, sanear


def test_comercio_simple_se_conserva_en_mayusculas():
    assert sanear("Compra en Tienda La Esquina") == "COMPRA EN TIENDA LA ESQUINA"


@pytest.mark.parametrize("texto", [
    "RAPPI 1234567890 BOGOTA", "RAPPI 1234 BOGOTA",
    "RAPPI 1234 5678 9012 BOGOTA",       # secuencias separadas por espacios
    "RAPPI 1234-5678-9012 BOGOTA",       # separadas por guiones
    "RAPPI 12 34 56 BOGOTA",             # 6 dígitos en grupos cortos
    "RAPPI 3-0-0-1 BOGOTA",
    "RAPPI 12/05/2026 BOGOTA",           # fecha exacta
    "RAPPI REF8A7C3B2 BOGOTA",           # token con 4+ dígitos mezclados
    "RAPPI １２３４５ BOGOTA",             # dígitos de ancho completo
])
def test_quita_secuencias_de_cuatro_o_mas_digitos(texto):
    out = sanear(texto)
    assert out is not None and not any(ch.isdigit() for ch in out.replace("８", "")), out
    assert out.startswith("RAPPI") and out.endswith("BOGOTA")


def test_conserva_numeros_cortos():
    assert sanear("TIENDA D1 SUCURSAL 24") == "TIENDA D1 SUCURSAL 24"


@pytest.mark.parametrize("texto", [
    "SPOTIFY juan.perez@gmail.com PREMIUM", "SPOTIFY JUAN @ GMAIL.COM PREMIUM",
    "SPOTIFY a_b+c@correo.univalle.edu.co PREMIUM",
])
def test_quita_correos(texto):
    out = sanear(texto)
    assert out == "SPOTIFY PREMIUM", out


@pytest.mark.parametrize("texto", [
    "COMPRA https://tienda.example.com/pedido/9 CAFE", "COMPRA www.tienda.com CAFE",
    "COMPRA tienda.com/ruta?x=1 CAFE", "COMPRA HTTP://X.CO CAFE",
])
def test_quita_urls(texto):
    out = sanear(texto)
    assert out == "COMPRA CAFE", out


def test_palabras_ocultar_sin_distinguir_acentos_ni_mayusculas():
    for oculto in ("maría", "MARIA", "María"):
        out = sanear("PAGO ALMUERZO Maria Fernanda Gomez", [oculto])
        assert out is not None and "MARIA" not in out.replace("Í", "I") and "MARÍA" not in out
    out = sanear("CAFÉ DE JOSÉ NÚÑEZ", ["jose núñez", "NUNEZ"])
    assert out == "CAFÉ DE", out
    out = sanear("Droguería PÉREZ-Gómez", ["perez-gomez"])
    assert out == "DROGUERÍA", out


def test_palabras_ocultar_con_espacios_flexibles_y_vacias():
    assert sanear("TIENDA Juan   Carlos SA", ["juan carlos"]) == "TIENDA SA"
    assert sanear("TIENDA ABC", ["", "   "]) == "TIENDA ABC"


def test_limite_de_80_caracteres():
    out = sanear("TIENDA " + "PALABRA " * 30)
    assert out is not None and len(out) <= MAX_CARACTERES and not out.endswith(" ")


@pytest.mark.parametrize("texto", [
    "TRANSFERENCIA A JUAN PEREZ", "Transf. a Maria", "NEQUI PEDRO", "ENVIO A 3001234567",
    "PAGO A LUCIA", "DAVIPLATA ANA", "Bre-B Carlos", "Pago A tercero",
])
def test_no_envia_pagos_entre_personas(texto):
    assert sanear(texto) is None


@pytest.mark.parametrize("texto", ["", "   ", "1234567890", "12 34 56", "--- ***", "AB", "x@y.com"])
def test_vacio_o_ambiguo_no_se_envia(texto):
    assert sanear(texto) is None


def test_es_idempotente_y_determinista():
    t = "Compra   en Éxito 1234-5678 ana@mail.com"
    a = sanear(t, ["ana"])
    assert a == sanear(t, ["ana"]) and sanear(a) == a


# --- endurecimiento (revisión t4) -------------------------------------------------------------


@pytest.mark.parametrize("texto", [
    "RAPPI 1, 2, 3, 4 BOGOTA", "RAPPI 1 . 2 ; 3 : 4 BOGOTA", "RAPPI 1_2_3_4 BOGOTA",
    "RAPPI 1 / 2 | 3 # 4 BOGOTA", "RAPPI 1\t2\n3 4 BOGOTA",
])
def test_digitos_separados_por_cualquier_puntuacion(texto):
    assert sanear(texto) == "RAPPI BOGOTA", texto


@pytest.mark.parametrize("texto, esperado", [
    ("D1 TIENDA 24 7", "D1 TIENDA 24 7"), ("7-ELEVEN 24 HORAS", "7-ELEVEN 24 HORAS"),
    ("TIENDA 3 SUCURSAL 5", "TIENDA 3 SUCURSAL 5"), ("C&A 2X1 CENTRO", "C&A 2X1 CENTRO"),
])
def test_el_patron_de_digitos_no_es_agresivo(texto, esperado):
    assert sanear(texto) == esperado


@pytest.mark.parametrize("oculta, texto", [
    ("Pedro", "TIENDA P.E.D.R.O SA"), ("Pedro", "TIENDA p e d r o SA"), ("P.E.D.R.O", "TIENDA PEDRO SA"),
    ("p-e-d-r-o", "TIENDA Pedro SA"), ("Pedro", "TIENDA PE​DRO SA"),       # ancho cero
    ("Pedro", "TIENDA ‮PEDRO‬ SA"), ("Pedro", "TIENDA PE­DRO SA"),  # bidi y guion blando
    ("Pedro", "TIENDA Реdro SA"),                                             # cirílico homógrafo
    ("Pedro", "TIENDA ＰＥＤＲＯ SA"),                                         # ancho completo (NFKC)
    ("Ñandú Pérez", "TIENDA NANDU...PEREZ SA"),
])
def test_palabras_ocultar_resisten_puntuacion_ancho_cero_y_homografos(oculta, texto):
    out = sanear(texto, [oculta])
    assert out == "TIENDA SA", (oculta, texto, out)


def test_caracteres_invisibles_no_rompen_los_patrones():
    assert sanear("RAPPI 12​34​56 BOGOTA") == "RAPPI BOGOTA"
    assert sanear("T​RANSFERENCIA A PEDRO") is None
    assert sanear("ТRANSFERENCIA A PEDRO") is None       # T cirílica


def test_no_promete_detectar_iniciales():
    assert sanear("CAFE J. PEREZ", ["Juan Perez"]) == "CAFE J. PEREZ"


def test_categoria_con_dato_sensible():
    from app.modulos.ia.saneador import contiene_dato_sensible as c

    assert c("Viaje de María", ["maría"]) and c("Cuenta 1234 5678") and c("info@x.com")
    assert c("www.mi-banco.com") and c("P.E.D.R.O gastos", ["pedro"])
    assert not c("Alimentación") and not c("Servicios", ["maría"]) and not c("Pago 2 cuotas")


@pytest.mark.parametrize("entrada", [
    "1" + " " * 299, "1 " * 150, "1." * 150, "a." * 150, "a@" * 150, "a " * 150 + "@", "A" * 300,
    "1" + "-" * 150 + "1" + "-" * 148, "http://" + "a." * 146, "x" * 100 + "@" + "y." * 99,
    "​" * 300, "1,2,3" * 60,
])
def test_sin_costo_cuadratico_con_entrada_hostil(entrada):
    import time

    inicio = time.perf_counter()
    sanear(entrada[:300], ["a", "pedro perez", "x" * 60])
    assert time.perf_counter() - inicio < 0.25
