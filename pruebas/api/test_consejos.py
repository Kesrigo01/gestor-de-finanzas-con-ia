"""Consejos de ahorro: reglas con evidencia visible, regeneración, descartes y IA aprobada (t5)."""

import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.umbrales import ARCHIVO
from pruebas.api.helpers import A
from pruebas.api.helpers_ia import categorias, crear_tx
from pruebas.api.helpers_t5 import (
    MES,
    aprobadas,
    gasto,
    generar_consejos,
    generar_resumen,
    listar_consejos,
    previa_consejos,
    redactor,
    sembrar_exceso,
)
from pruebas.conftest import hacer_cliente

D = Decimal
PLANTILLA_EXCESO = ("Su gasto en {{categoria}} de {{mes}} fue {{gasto}}, sobre el promedio de "
                    "{{promedio}}; conviene vigilar esta categoría.")


@pytest.fixture
def cuenta_ia(cliente_ia):
    return cliente_ia.post(f"{A}/cuentas", json={"nombre": "Principal", "tipo": "ahorros"}).json()


def activos(r):
    return [x for x in r["items"] if x["estado"] == "activo"]


def valores(item):
    return {v["clave"]: v["valor"] for v in item["evidencia"]["valores"]}


def suscripcion(c, cuenta, importes, inicio=date(2026, 8, 12), comercio="NETFLIX COM 12345", dias=30):
    return [crear_tx(c, cuenta, comercio, importe=f"-{x}", fecha=(inicio + timedelta(days=dias * i)).isoformat())
            ["id"] for i, x in enumerate(importes)]


# -- mes completo -----------------------------------------------------------------------------
def test_mes_en_curso_no_tiene_consejos(cliente, cuenta):
    from app.modulos.tablero.servicio import hoy

    mes = hoy().strftime("%Y-%m")
    r = listar_consejos(cliente, mes)
    assert (r["estado"], r["completo"], r["items"]) == ("no_disponible", False, [])
    g = generar_consejos(cliente, mes)
    assert g.status_code == 409 and g.json()["codigo"] == "mes_incompleto"
    assert cliente.post(f"{A}/consejos/{mes}/previa").status_code == 409
    assert listar_consejos(cliente, "2099-01")["estado"] == "no_disponible"


def test_mes_invalido_y_obligatorio(cliente):
    assert cliente.get(f"{A}/consejos").status_code == 422
    assert cliente.get(f"{A}/consejos", params={"mes": "xx"}).status_code == 422


def test_sin_datos_no_hay_consejos_y_esta_vigente(cliente, cuenta):
    r = generar_consejos(cliente).json()
    assert (r["estado"], r["items"], r["detectados"]) == ("vigente", [], 0)


# -- exceso_categoria -------------------------------------------------------------------------
def test_exceso_con_evidencia_completa(cliente, cuenta):
    cat, ids = sembrar_exceso(cliente, cuenta)
    assert listar_consejos(cliente)["estado"] == "sin_generar"
    r = generar_consejos(cliente).json()
    [c] = r["items"]
    assert (c["regla"], c["estado"], c["origen"], c["clave"]) == ("exceso_categoria", "activo", "plantilla", cat)
    e = c["evidencia"]
    assert valores(c) == {"gasto": "300000.00", "promedio": "250000.00", "diferencia": "50000.00",
                          "razon_pct": "120.0"}
    assert e["periodo"] == "2026-10" and e["periodo_base"] == ["2026-07", "2026-08", "2026-09"]
    assert e["transacciones"] == ids and e["categoria_nombre"] == "Alimentación"
    assert "120" in e["formula"] and "50.000" in e["formula"] and e["umbral"]
    assert [d["valor"] for d in e["detalle"]] == ["250000.00"] * 3
    t = c["texto"].replace(" ", " ")
    assert "Alimentación" in t and "$ 300.000" in t and "$ 50.000" in t and "$ 250.000" in t and "{{" not in t
    assert r["estado"] == "vigente" and r["completo"] is True and r["ia_estado"] is None
    assert listar_consejos(cliente)["items"][0]["id"] == c["id"]


def test_exceso_un_centavo_por_debajo_no_aparece(cliente, cuenta):
    sembrar_exceso(cliente, cuenta, mes="299999.99")
    assert generar_consejos(cliente).json()["items"] == []


def test_exceso_necesita_tres_meses_previos_con_datos(cliente, cuenta):
    cat = categorias(cliente)["Alimentación"]
    gasto(cliente, cuenta, "2026-08", "250000.00", cat)
    gasto(cliente, cuenta, "2026-09", "250000.00", cat)
    gasto(cliente, cuenta, MES, "900000.00", cat)
    assert generar_consejos(cliente).json()["items"] == []


def test_exceso_cuenta_el_mes_sin_gasto_en_la_categoria_como_cero(cliente, cuenta):
    cats = categorias(cliente)
    gasto(cliente, cuenta, "2026-07", "300000.00", cats["Alimentación"])
    gasto(cliente, cuenta, "2026-08", "10000.00", cats["Transporte"])  # mes con datos, sin esta categoría
    gasto(cliente, cuenta, "2026-09", "10000.00", cats["Transporte"])
    gasto(cliente, cuenta, MES, "200000.00", cats["Alimentación"])
    [c] = generar_consejos(cliente).json()["items"]
    assert valores(c)["promedio"] == "100000.00"


def test_umbrales_configurables_por_archivo(limpia, tmp_path):
    f = tmp_path / "umbrales.toml"
    f.write_text(ARCHIVO.read_text().replace("razon_pct = 120 ", "razon_pct = 130 "))
    c = hacer_cliente(limpia, umbrales_archivo=str(f))
    try:
        cuenta = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        sembrar_exceso(c, cuenta)  # 120 % exacto: ya no alcanza con el umbral de 130 %
        assert generar_consejos(c).json()["items"] == []
    finally:
        c.__exit__(None, None, None)


# -- presupuesto_superado ---------------------------------------------------------------------
def test_presupuesto_superado(cliente, cuenta):
    cat = categorias(cliente)["Transporte"]
    assert cliente.put(f"{A}/presupuestos/{cat}/{MES}", json={"importe": "100000.00"}).status_code == 200
    t1 = gasto(cliente, cuenta, MES, "60000.00", cat)["id"]
    t2 = gasto(cliente, cuenta, MES, "40000.01", cat)["id"]
    [c] = generar_consejos(cliente).json()["items"]
    assert c["regla"] == "presupuesto_superado" and valores(c) == {
        "gasto": "100000.01", "presupuesto": "100000.00", "exceso": "0.01", "uso_pct": "100.0"}
    assert c["evidencia"]["transacciones"] == [t1, t2]  # las de mayor importe primero
    assert "$ 100.000" in c["texto"].replace(" ", " ")


def test_presupuesto_exacto_o_en_cero_no_aparece(cliente, cuenta):
    cats = categorias(cliente)
    cliente.put(f"{A}/presupuestos/{cats['Transporte']}/{MES}", json={"importe": "100000.00"})
    cliente.put(f"{A}/presupuestos/{cats['Alimentación']}/{MES}", json={"importe": "0.00"})
    gasto(cliente, cuenta, MES, "100000.00", cats["Transporte"])
    gasto(cliente, cuenta, MES, "5000000.00", cats["Alimentación"])
    assert generar_consejos(cliente).json()["items"] == []


# -- suscripcion y subida_recurrente ----------------------------------------------------------
def test_suscripcion_con_ids_de_los_cargos(cliente, cuenta):
    ids = suscripcion(cliente, cuenta, ["30000.00", "30000.00", "30000.00"])
    [c] = generar_consejos(cliente).json()["items"]
    assert c["regla"] == "suscripcion" and c["clave"] == "NETFLIX COM"
    assert valores(c) == {"n_cargos": "3", "mediana": "30000.00", "desviacion_pct": "0.0"}
    assert c["evidencia"]["transacciones"] == ids and c["evidencia"]["intervalos_dias"] == [30, 30]
    assert [x["importe"] for x in c["evidencia"]["cargos"]] == ["30000.00"] * 3
    assert "Netflix Com" in c["texto"]


def test_subida_recurrente(cliente, cuenta):
    suscripcion(cliente, cuenta, ["100000.00"] * 3 + ["110000.00"], inicio=date(2026, 7, 5))
    [c] = generar_consejos(cliente).json()["items"]
    assert c["regla"] == "subida_recurrente"
    assert valores(c)["aumento_pct"] == "10.0" and valores(c)["ultimo"] == "110000.00"
    assert len(c["evidencia"]["transacciones"]) == 4


def test_dos_cargos_o_fuera_de_rango_no_son_suscripcion(cliente, cuenta):
    suscripcion(cliente, cuenta, ["30000.00"] * 3, dias=36)  # 36 días: fuera de 25–35
    suscripcion(cliente, cuenta, ["30000.00"] * 2, comercio="SPOTIFY 55555")
    assert generar_consejos(cliente).json()["items"] == []


def test_transacciones_anuladas_no_cuentan(cliente, cuenta):
    ids = suscripcion(cliente, cuenta, ["30000.00"] * 3)
    cliente.delete(f"{A}/transacciones/{ids[1]}")
    assert generar_consejos(cliente).json()["items"] == []


# -- regenerar, descartar, obsoleto -----------------------------------------------------------
def test_regenerar_es_idempotente(cliente, cuenta, motor_prop):
    sembrar_exceso(cliente, cuenta)
    a = generar_consejos(cliente).json()["items"]
    b = generar_consejos(cliente).json()["items"]
    assert [x["id"] for x in a] == [x["id"] for x in b] and a[0]["texto"] == b[0]["texto"]
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT count(*) FROM consejos")).scalar() == 1


def test_descartado_sigue_descartado_mientras_no_cambie_la_evidencia(cliente, cuenta):
    cat, _ = sembrar_exceso(cliente, cuenta)
    [c] = generar_consejos(cliente).json()["items"]
    r = cliente.patch(f"{A}/consejos/{c['id']}", json={"estado": "descartado"})
    assert r.status_code == 200 and r.json()["estado"] == "descartado" and r.json()["mes"] == MES
    # regenerar sin cambios: sigue descartado y el listado está vigente
    r = generar_consejos(cliente).json()
    assert [x["estado"] for x in r["items"]] == ["descartado"] and r["estado"] == "vigente"
    # renombrar la categoría no cambia la evidencia: sigue descartado
    cliente.patch(f"{A}/categorias/{cat}", json={"nombre": "Comida"})
    assert [x["estado"] for x in generar_consejos(cliente).json()["items"]] == ["descartado"]
    # evidencia nueva (otro gasto en la categoría): vuelve a activo con las cifras nuevas
    gasto(cliente, cuenta, MES, "20000.00", cat)
    r = generar_consejos(cliente).json()
    [c2] = r["items"]
    assert c2["id"] == c["id"] and c2["estado"] == "activo" and valores(c2)["gasto"] == "320000.00"
    assert "Comida" in c2["texto"]
    # restaurar a mano también es posible
    cliente.patch(f"{A}/consejos/{c['id']}", json={"estado": "descartado"})
    assert cliente.patch(f"{A}/consejos/{c['id']}", json={"estado": "activo"}).json()["estado"] == "activo"


def test_lo_que_ya_no_aplica_pasa_a_obsoleto_y_no_se_puede_tocar(cliente, cuenta):
    cat, ids = sembrar_exceso(cliente, cuenta)
    [c] = generar_consejos(cliente).json()["items"]
    cliente.delete(f"{A}/transacciones/{ids[0]}")  # octubre queda sin el gasto
    assert listar_consejos(cliente)["estado"] == "desactualizado"
    r = generar_consejos(cliente).json()
    assert [x["estado"] for x in r["items"]] == ["obsoleto"] and r["estado"] == "vigente"
    p = cliente.patch(f"{A}/consejos/{c['id']}", json={"estado": "descartado"})
    assert p.status_code == 409 and p.json()["codigo"] == "consejo_obsoleto"
    # si vuelve a aplicar con la misma evidencia, se reactiva
    gasto(cliente, cuenta, MES, "300000.00", cat)
    assert [x["estado"] for x in generar_consejos(cliente).json()["items"]] == ["activo"]


def test_listado_marca_desactualizado_cuando_cambian_los_movimientos(cliente, cuenta):
    cat, _ = sembrar_exceso(cliente, cuenta)
    assert listar_consejos(cliente)["estado"] == "sin_generar"
    assert listar_consejos(cliente)["detectados"] == 1
    generar_consejos(cliente)
    assert listar_consejos(cliente)["estado"] == "vigente"
    gasto(cliente, cuenta, MES, "5000.00", cat)
    assert listar_consejos(cliente)["estado"] == "desactualizado"


def test_get_no_escribe(cliente, cuenta, motor_prop):
    sembrar_exceso(cliente, cuenta)
    listar_consejos(cliente)
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT count(*) FROM consejos")).scalar() == 0


def test_tope_de_consejos_por_mes(limpia, tmp_path):
    f = tmp_path / "u.toml"
    f.write_text(ARCHIVO.read_text().replace("max_consejos = 12", "max_consejos = 1"))
    c = hacer_cliente(limpia, umbrales_archivo=str(f))
    try:
        cuenta = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        cats = categorias(c)
        for n in ("Alimentación", "Transporte"):
            for m in ("2026-07", "2026-08", "2026-09"):
                gasto(c, cuenta, m, "250000.00", cats[n])
            gasto(c, cuenta, MES, "400000.00" if n == "Transporte" else "300000.00", cats[n])
        [x] = generar_consejos(c).json()["items"]
        assert x["evidencia"]["categoria_nombre"] == "Transporte"  # mayor diferencia primero
    finally:
        c.__exit__(None, None, None)


# -- IA ---------------------------------------------------------------------------------------
def test_ia_apagada_previa_vacia_y_texto_local(cliente, cuenta):
    sembrar_exceso(cliente, cuenta)
    p = previa_consejos(cliente)
    assert (p["ia_estado"], p["solicitudes"]) == ("deshabilitada", [])
    r = generar_consejos(cliente, usar_ia=True, aprobadas_=["x"]).json()
    assert (r["ia_estado"], r["items"][0]["origen"]) == ("deshabilitada", "plantilla")


def test_previa_exacta_aprobacion_y_texto_de_la_ia(cliente_ia, cuenta_ia, ia_falsa):
    cat, _ = sembrar_exceso(cliente_ia, cuenta_ia)
    ia_falsa.por_defecto = redactor(PLANTILLA_EXCESO)
    p = previa_consejos(cliente_ia)
    assert p["ia_estado"] is None and len(p["solicitudes"]) == 1
    sol = p["solicitudes"][0]
    assert sol["entrada"]["regla"] == "exceso_categoria" and sol["entrada"]["hechos"] == {"intensidad": "moderada"}
    # sin aprobar no sale nada
    assert generar_consejos(cliente_ia, usar_ia=True).status_code == 409 and ia_falsa.solicitudes == []
    r = generar_consejos(cliente_ia, usar_ia=True, aprobadas_=aprobadas(p)).json()
    [c] = r["items"]
    assert (c["origen"], r["ia_estado"]) == ("ia", "usada")
    assert c["texto"].replace(" ", " ") == (
        "Su gasto en Alimentación de octubre de 2026 fue $ 300.000, sobre el promedio de $ 250.000; "
        "conviene vigilar esta categoría.")
    enviado = ia_falsa.solicitudes[0]
    assert json.loads(enviado.usuario) == sol["entrada"] and enviado.max_tokens == 1000
    crudo = enviado.usuario + enviado.sistema
    for prohibido in ("Alimentación", "300000", "250000", cat, "2026", "COMPRA"):
        assert prohibido not in crudo
    assert not any(ch.isdigit() for ch in enviado.usuario)


def test_entradas_iguales_comparten_una_sola_llamada(cliente_ia, cuenta_ia, ia_falsa):
    cats = categorias(cliente_ia)
    for n in ("Alimentación", "Transporte"):
        for m in ("2026-07", "2026-08", "2026-09"):
            gasto(cliente_ia, cuenta_ia, m, "250000.00", cats[n])
        gasto(cliente_ia, cuenta_ia, MES, "300000.00", cats[n])
    ia_falsa.por_defecto = redactor(PLANTILLA_EXCESO)
    p = previa_consejos(cliente_ia)
    assert len(p["solicitudes"]) == 1  # misma regla y misma intensidad: la misma entrada
    r = generar_consejos(cliente_ia, usar_ia=True, aprobadas_=aprobadas(p)).json()
    assert [x["origen"] for x in r["items"]] == ["ia", "ia"] and len(ia_falsa.solicitudes) == 1
    nombres = sorted(x["evidencia"]["categoria_nombre"] for x in r["items"])
    assert all(n in x["texto"] for n, x in zip(nombres, sorted(r["items"], key=lambda i: i["evidencia"]["categoria_nombre"]), strict=True))


@pytest.mark.parametrize("plantilla", [
    "Su gasto en {{categoria}} fue {{gasto}} y subió {{inventado}} desde el mes pasado.",
    "Su gasto en {{categoria}} fue alto este mes, revise sus compras con calma y tiempo.",  # sin {{gasto}}
    "Su gasto en {{categoria}} fue {{gasto}}, un 20 más que antes de este mes sin duda.",
    "Su gasto en {{categoria}} fue {{gasto}}, cerca del doble de lo normal en este mes.",
    "Su gasto en {{categoria}} fue {{gasto}} <script>alert(1)</script> este mes.",
])
def test_consejo_invalido_de_la_ia_usa_la_plantilla_local(cliente_ia, cuenta_ia, ia_falsa, plantilla):
    sembrar_exceso(cliente_ia, cuenta_ia)
    ia_falsa.por_defecto = redactor(plantilla)
    r = generar_consejos(cliente_ia, usar_ia=True,
                         aprobadas_=aprobadas(previa_consejos(cliente_ia))).json()
    assert (r["items"][0]["origen"], r["ia_estado"]) == ("plantilla", "respuesta_invalida")
    assert "<script>" not in r["items"][0]["texto"] and "$" in r["items"][0]["texto"]


def test_ia_mejora_texto_existente_con_misma_evidencia_y_se_guarda_la_respuesta(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    sembrar_exceso(cliente_ia, cuenta_ia)
    [local] = generar_consejos(cliente_ia).json()["items"]
    assert local["origen"] == "plantilla" and ia_falsa.solicitudes == []
    ia_falsa.por_defecto = redactor(PLANTILLA_EXCESO)
    r = generar_consejos(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_consejos(cliente_ia))).json()
    [c] = r["items"]
    assert c["id"] == local["id"] and c["origen"] == "ia"
    with motor_prop.connect() as db:
        assert db.execute(text("SELECT respuesta_ia_id IS NOT NULL FROM consejos")).scalar() is True
    # con todo en IA, una nueva previa ya no pide enviar nada
    assert previa_consejos(cliente_ia)["solicitudes"] == []


def test_tope_de_llamadas_de_ia_por_generacion(limpia, ia_falsa, tmp_path):
    f = tmp_path / "u.toml"
    f.write_text(ARCHIVO.read_text().replace("max_llamadas_ia = 6", "max_llamadas_ia = 1"))
    c = hacer_cliente(limpia, proveedor_ia=ia_falsa, ia_habilitada=True, umbrales_archivo=str(f))
    try:
        cuenta = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        sembrar_exceso(c, cuenta)
        cat = categorias(c)["Transporte"]
        c.put(f"{A}/presupuestos/{cat}/{MES}", json={"importe": "1000.00"})
        gasto(c, cuenta, MES, "5000.00", cat)
        ia_falsa.por_defecto = redactor(
            "Su gasto en {{categoria}} de {{mes}} fue {{gasto}} frente a un presupuesto de {{presupuesto}}.")
        p = previa_consejos(c)
        assert len(p["solicitudes"]) == 1  # dos reglas distintas pero solo una llamada permitida
        r = generar_consejos(c, usar_ia=True, aprobadas_=aprobadas(p)).json()
        assert sorted(x["origen"] for x in r["items"]) == ["ia", "plantilla"]
    finally:
        c.__exit__(None, None, None)


def test_tope_mensual_agotado_deja_las_plantillas_locales(limpia, ia_falsa):
    c = hacer_cliente(limpia, proveedor_ia=ia_falsa, ia_habilitada=True, ia_tope_usd_mensual="0.0001")
    try:
        cuenta = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        sembrar_exceso(c, cuenta)
        ia_falsa.por_defecto = redactor(PLANTILLA_EXCESO)
        r = generar_consejos(c, usar_ia=True, aprobadas_=aprobadas(previa_consejos(c))).json()
        assert (r["ia_estado"], r["items"][0]["origen"]) == ("tope_agotado", "plantilla")
        assert ia_falsa.solicitudes == []
    finally:
        c.__exit__(None, None, None)


# -- aislamiento ------------------------------------------------------------------------------
def test_aislamiento_entre_usuarios(cliente, cliente_b, cuenta):
    sembrar_exceso(cliente, cuenta)
    [c] = generar_consejos(cliente).json()["items"]
    assert listar_consejos(cliente_b)["items"] == []
    assert cliente_b.patch(f"{A}/consejos/{c['id']}", json={"estado": "descartado"}).status_code == 404
    assert generar_consejos(cliente_b).json()["items"] == []
    assert listar_consejos(cliente)["items"][0]["estado"] == "activo"


def test_consejos_y_resumen_comparten_la_misma_base_sin_interferir(cliente, cuenta):
    sembrar_exceso(cliente, cuenta)
    assert generar_resumen(cliente).status_code == 200
    assert len(generar_consejos(cliente).json()["items"]) == 1
