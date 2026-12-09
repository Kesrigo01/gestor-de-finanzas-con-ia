"""Validador de plantillas con marcadores (arquitectura §7): lo que la IA no puede escribir."""

import pytest

from app.formato import NBSP, cop, mes_es, porcentaje
from app.modulos.ia import plantillas
from app.modulos.ia.validador import ErrorValidacion
from app.umbrales import umbrales_por_defecto

NUM = umbrales_por_defecto().numerales
PERM = {"mes", "gasto_total", "ingreso_total", "balance", "cat_1_nombre"}
OBL = {"gasto_total", "balance"}
BUENA = "En {{mes}} su gasto fue de {{gasto_total}} y su balance de {{ gasto_total }}, {{balance}}."


def validar(t, perm=PERM, obl=OBL, **kw):
    return plantillas.validar_plantilla(t, perm, obl, NUM, **kw)


def test_plantilla_valida_se_normaliza():
    assert validar("  En {{mes}}   su gasto fue {{gasto_total}}\n y su saldo {{balance}}. ") == \
        "En {{mes}} su gasto fue {{gasto_total}} y su saldo {{balance}}."
    assert validar(BUENA).count("{{") == 4


@pytest.mark.parametrize("texto,codigo", [
    ("En {{mes}} su gasto fue {{gasto_total}} y el saldo {{inventado}}.", "marcador_desconocido"),
    ("En {{mes}} su gasto fue {{gasto_total}} sin el saldo final, nada más.", "marcador_faltante"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}} en 2 compras grandes", "digito"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}} en ٣ compras grandes", "digito"),  # árabe-índico
    ("En {{mes}} gastó {{gasto_total}} y {{balance}} en ② compras grandes", "digito"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}, un diez por ciento más", "numeral_en_palabras"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}, casi un MILLÓN de pesos", "numeral_en_palabras"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}, hubo veintiuna compras", "numeral_en_palabras"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}, treinta y cinco días", "numeral_en_palabras"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}, subió el porcentaje 5%", "digito"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}, subió mucho %", "caracter_prohibido"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}} <b>mucho</b>", "caracter_prohibido"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}} {algo} raro", "caracter_prohibido"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}} {{mal marcador}}", "caracter_prohibido"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}; vea www.banco.co ya", "enlace"),
    ("En {{mes}} gastó {{gasto_total}} y {{balance}}​ con espacio de ancho cero", "caracter_prohibido"),
    ("x" * 700 + "{{gasto_total}} {{balance}}", "plantilla_longitud"),
])
def test_rechazos(texto, codigo):
    with pytest.raises(ErrorValidacion, match=codigo):
        validar(texto)


def test_demasiado_corta():
    with pytest.raises(ErrorValidacion, match="plantilla_longitud"):
        validar("{{gasto}} ok", perm={"gasto"}, obl={"gasto"})


def test_no_texto():
    with pytest.raises(ErrorValidacion):
        validar(["lista"])


def test_marcador_dentro_de_digitos_no_oculta_digitos():
    with pytest.raises(ErrorValidacion, match="digito"):
        validar("En {{mes}} gastó {{gasto_total}} y {{balance}} 1{{mes}}")


def test_un_y_una_no_son_numerales():
    assert validar("Una compra grande en {{mes}} movió {{gasto_total}} y un saldo de {{balance}}.")


def test_renderizar_sustituye_y_escapa_el_html():
    out = plantillas.renderizar("Gastó {{gasto_total}} en {{cat_1_nombre}}.",
                                {"gasto_total": cop("1234567.00"), "cat_1_nombre": "<script>alert(1)</script> & co"})
    assert "<script>" not in out and "&lt;script&gt;" in out and "&amp; co" in out
    assert out.startswith("Gastó $ 1.234.567 en")


def test_renderizar_escapa_comillas_de_la_propia_plantilla():
    assert plantillas.renderizar("Dijo 'hola' {{mes}}", {"mes": "x"}) == "Dijo &#x27;hola&#x27; x"


def test_marcadores_con_espacios_se_sustituyen():
    assert plantillas.renderizar("a {{ mes }} b", {"mes": "X"}) == "a X b"
    assert plantillas.marcadores("a {{ mes }} {{gasto_total}}") == {"mes", "gasto_total"}


def test_formato_es_co():
    assert cop("0.00") == f"${NBSP}0"
    assert cop("1500000.00") == f"${NBSP}1.500.000"
    assert cop("-45000.50") == f"-${NBSP}45.000,50"
    assert cop("999.99") == f"${NBSP}999,99"
    assert porcentaje("12.54") == f"12,5{NBSP}%"
    assert porcentaje("0.05") == f"0,1{NBSP}%"  # mitad hacia arriba, como el cliente
    assert mes_es(__import__("datetime").date(2026, 1, 1)) == "enero de 2026"


# -- alfabeto y numerales ampliados -----------------------------------------------------------
@pytest.mark.parametrize("extra", ["三", "千", "½", "٣", "②", "四", "Д", "α", "😀", "/", "_", "#", "$", "*", "+", "="])
def test_prosa_solo_letras_latinas_y_puntuacion_basica(extra):
    with pytest.raises(ErrorValidacion):
        validar(f"En {{{{mes}}}} gastó {{{{gasto_total}}}} y {{{{balance}}}} {extra} mucho más")


def test_prosa_acepta_acentos_enie_y_puntuacion_española():
    assert validar("¡Ojo! En {{mes}} gastó {{gasto_total}} («más» de lo habitual); su saldo: {{balance}}, ñandú.")


@pytest.mark.parametrize("palabra", [
    "decenas", "docenas", "centenares", "centenar", "millar", "millares", "billón", "billones",
    "veintena", "treintena", "duplicó", "duplicar", "duplica", "duplicado", "triplicó", "triplicar",
    "cuadruplicó", "tercio", "cuarto", "mitad", "doble", "triple", "primero", "segunda", "tercera",
    "MILES", "cientos", "veinticinco", "cuarenta y ocho",
])
def test_numerales_derivados_plurales_y_ordinales_se_rechazan(palabra):
    with pytest.raises(ErrorValidacion, match="numeral_en_palabras"):
        validar(f"En {{{{mes}}}} gastó {{{{gasto_total}}}} y {{{{balance}}}}; fue {palabra} veces algo.")


# -- coherencia con los hechos ----------------------------------------------------------------
GASTO_SUBE = [(("gasto_",), ("gast",), "sube"), (("ingreso_",), ("ingres",), "baja"),
              (("cat_1_",), (), "nueva"), (("cat_2_",), (), "baja")]


def coherente(texto, esperados=GASTO_SUBE):
    plantillas.validar_coherencia(texto, esperados)


def test_coherencia_acepta_lo_que_concuerda_o_no_cambia():
    coherente("El gasto subió {{gasto_dif}} y el ingreso bajó {{ingreso_dif}}.")
    coherente("Su gasto aumentó mientras sus ingresos disminuyeron.")
    coherente("El balance bajó este mes.")  # el balance no tiene hecho de tendencia
    coherente("Conviene bajar el gasto en el mes siguiente.")  # infinitivo = consejo, no hecho
    coherente("{{cat_2_nombre}} bajó frente al mes pasado.")


@pytest.mark.parametrize("texto", [
    "El gasto bajó {{gasto_dif}} frente al mes pasado.",
    "El {{gasto_total}} disminuyó.",
    "Su gasto cayó y su ingreso subió.",
    "El gasto subió y el ingreso aumentó.",
    "{{cat_1_nombre}} creció mucho.",  # nueva: no hay mes anterior que comparar
    "{{cat_2_nombre}} subió bastante.",
    "Los ingresos crecieron, pero el gasto redujo.",
])
def test_coherencia_rechaza_verbos_que_contradicen_el_hecho(texto):
    with pytest.raises(ErrorValidacion, match="incoherente_con_los_hechos"):
        coherente(texto)


@pytest.mark.parametrize("tendencia", ["estable", "sin_comparacion"])
def test_coherencia_sin_cambio_no_admite_verbos_de_cambio(tendencia):
    esperados = [(("gasto_",), ("gast",), tendencia)]
    coherente("El gasto se mantuvo en {{gasto_total}}.", esperados)
    for v in ("subió", "bajó"):
        with pytest.raises(ErrorValidacion):
            coherente(f"El gasto {v} este mes.", esperados)


@pytest.mark.parametrize("romano", ["XII", "Ⅻ", "IV", "MM"])
def test_numeros_romanos_se_rechazan(romano):
    with pytest.raises(ErrorValidacion, match="numeral_en_palabras"):
        validar(f"En {{{{mes}}}} gastó {{{{gasto_total}}}} y {{{{balance}}}} en el siglo {romano} nada más")
