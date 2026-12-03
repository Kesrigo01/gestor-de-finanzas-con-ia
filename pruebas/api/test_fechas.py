"""Rango razonable de fechas (2000-01-01 a 2100-12-31) en transacciones, presupuestos e importación."""

import pytest

from app.comun import FECHA_MAX, FECHA_MIN, mes_a_fecha
from app.errores import ErrorApi
from app.modulos.importacion import lector
from pruebas.api.helpers import A, confirmar, crear_perfil, filas, previa, transacciones
from pruebas.datos.csvs import PERFIL_SIGNO, csv_signo

DENTRO = ["2000-01-01", "2100-12-31", "2026-03-01"]
FUERA = ["1999-12-31", "2101-01-01", "0001-01-01", "9999-12-31"]


def _alta(c, cuenta, fecha):
    return c.post(f"{A}/transacciones", json={"cuenta_id": cuenta["id"], "fecha": fecha,
                                              "importe": "-1.00", "descripcion": "x"})


@pytest.mark.parametrize("fecha", DENTRO)
def test_alta_acepta_los_limites_exactos(cliente, cuenta, fecha):
    assert _alta(cliente, cuenta, fecha).status_code == 201


@pytest.mark.parametrize("fecha", FUERA)
def test_alta_rechaza_fechas_fuera_de_rango(cliente, cuenta, fecha):
    r = _alta(cliente, cuenta, fecha)
    assert r.status_code == 422 and r.json()["codigo"] == "validacion"
    assert transacciones(cliente) == []


def test_patch_valida_el_rango_y_no_cambia_nada_si_falla(cliente, cuenta):
    t = _alta(cliente, cuenta, "2026-03-01").json()
    for f in FUERA:
        assert cliente.patch(f"{A}/transacciones/{t['id']}", json={"fecha": f}).status_code == 422
    assert transacciones(cliente)[0]["fecha"] == "2026-03-01"
    for f in ("2000-01-01", "2100-12-31"):
        r = cliente.patch(f"{A}/transacciones/{t['id']}", json={"fecha": f})
        assert r.status_code == 200 and r.json()["fecha"] == f


def test_presupuestos_rechaza_meses_fuera_de_rango(cliente):
    cat = cliente.get(f"{A}/categorias?limite=200").json()["items"][0]["id"]
    for mes in ("1999-12", "2101-01", "0001-01", "9999-12"):
        r = cliente.put(f"{A}/presupuestos/{cat}/{mes}", json={"importe": "1.00"})
        assert r.status_code == 422 and r.json()["codigo"] == "mes_invalido", mes
        assert cliente.get(f"{A}/presupuestos", params={"mes": mes}).status_code == 422
    for mes in ("2000-01", "2100-12"):
        assert cliente.put(f"{A}/presupuestos/{cat}/{mes}", json={"importe": "1.00"}).status_code == 200


def test_importacion_marca_la_fila_y_no_rompe_la_previa(cliente, cuenta):
    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo([
        ("01/01/2000", "LIMITE INFERIOR", "-1,00", ""), ("31/12/2100", "LIMITE SUPERIOR", "-2,00", ""),
        ("31/12/1999", "ANTES", "-3,00", ""), ("01/01/2101", "DESPUES", "-4,00", ""),
        ("01/01/0001", "AÑO UNO", "-5,00", "")]))
    assert (imp["total"], imp["nuevas"], imp["errores"]) == (5, 2, 3)
    malas = filas(cliente, imp["id"], estado="error")
    assert [f["error_codigo"] for f in malas] == ["fecha_fuera_de_rango"] * 3
    assert all(f["fecha"] is None for f in malas)
    assert confirmar(cliente, imp["id"]).status_code == 409  # hay errores sin aceptar
    assert confirmar(cliente, imp["id"], aceptar_errores=True).status_code == 200
    assert sorted(t["descripcion"] for t in transacciones(cliente)) == ["LIMITE INFERIOR", "LIMITE SUPERIOR"]


def test_lector_y_mes_a_fecha_comparten_la_constante():
    assert (FECHA_MIN.isoformat(), FECHA_MAX.isoformat()) == ("2000-01-01", "2100-12-31")
    for anio in range(1998, 2103):
        for mes in (1, 12):
            fila = lector.leer_csv(csv_signo([(f"01/{mes:02d}/{anio}", "X", "-1,00", "")]),
                                   lector.ConfigCsv.model_validate(PERFIL_SIGNO), 100, 300)[0]
            try:
                mes_a_fecha(f"{anio}-{mes:02d}")
                api_ok = True
            except ErrorApi:
                api_ok = False
            assert (fila.error is None) == api_ok, (anio, mes)
