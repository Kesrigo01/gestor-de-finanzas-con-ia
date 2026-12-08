"""Precedencia exacta de reglas (arquitectura §6): sin base de datos."""

from decimal import Decimal
from uuid import UUID

import pytest

from app.modelos import Regla, Transaccion
from app.modulos.clasificacion.servicio import CONF_REGLA, elegible, elegir_regla


def regla(n: int, tipo="contiene", patron="UBER", origen="usuario", prioridad=100):
    return Regla(id=UUID(int=n), categoria_id=UUID(int=1000 + n), naturaleza="gasto",
                 tipo_patron=tipo, patron=patron, prioridad=prioridad, origen=origen, activa=True)


def test_correccion_antes_que_usuario_aunque_sea_menos_especifica():
    u = regla(1, "exacto", "UBER TRIP")
    c = regla(2, "contiene", "UBER", origen="correccion")
    assert elegir_regla([u, c], "UBER TRIP").id == c.id


def test_exacto_antes_que_prefijo_antes_que_contiene():
    cont, pref, exa = regla(1, "contiene", "UBER"), regla(2, "prefijo", "UBER"), regla(3, "exacto", "UBER TRIP")
    assert elegir_regla([cont, pref, exa], "UBER TRIP").id == exa.id
    assert elegir_regla([cont, pref], "UBER TRIP").id == pref.id
    assert elegir_regla([cont], "UBER TRIP").id == cont.id


def test_prioridad_menor_luego_patron_mas_largo_luego_id():
    a = regla(5, "contiene", "UBER", prioridad=50)
    b = regla(1, "contiene", "UBER TRIP", prioridad=100)
    assert elegir_regla([b, a], "UBER TRIP").id == a.id        # prioridad menor gana
    c, d = regla(7, "contiene", "UBER"), regla(3, "contiene", "UBER TR")
    assert elegir_regla([c, d], "UBER TRIP").id == d.id        # patrón más largo
    e, f = regla(9, "contiene", "UBER"), regla(4, "contiene", "TRIP")
    assert elegir_regla([e, f], "UBER TRIP").id == f.id        # mismo largo: menor ID


def test_sin_coincidencia_y_comercio_vacio():
    assert elegir_regla([regla(1)], "RAPPI") is None
    assert elegir_regla([regla(1)], "") is None


def test_confianzas_por_tipo():
    assert CONF_REGLA == {"exacto": Decimal("1.000"), "prefijo": Decimal("0.950"),
                          "contiene": Decimal("0.900")}


def _t(**kw):
    base = {"tipo": "gasto", "categoria_id": None, "origen_categoria": "ninguno", "anulada_en": None}
    return Transaccion(**{**base, **kw})


def test_elegibilidad_manual_nunca_se_sobrescribe():
    cat = UUID(int=1)
    assert elegible(_t(), False)
    assert not elegible(_t(categoria_id=cat, origen_categoria="manual"), True)
    assert not elegible(_t(categoria_id=cat, origen_categoria="regla"), False)  # exige reclasificar
    assert elegible(_t(categoria_id=cat, origen_categoria="regla"), True)
    assert elegible(_t(categoria_id=cat, origen_categoria="ia"), True)
    assert not elegible(_t(tipo="transferencia"), True)
    assert not elegible(_t(anulada_en="2026-01-01"), True)


@pytest.mark.parametrize("tipo", ["exacto", "prefijo", "contiene"])
def test_coincidencia_por_tipo(tipo):
    r = regla(1, tipo, "UBER")
    esperado = {"exacto": ["UBER"], "prefijo": ["UBER", "UBER TRIP"],
                "contiene": ["UBER", "UBER TRIP", "PAGO UBER"]}[tipo]
    candidatos = ["UBER", "UBER TRIP", "PAGO UBER", "RAPPI"]
    assert [c for c in candidatos if elegir_regla([r], c)] == esperado
