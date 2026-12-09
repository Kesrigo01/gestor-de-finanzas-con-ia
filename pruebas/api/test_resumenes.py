"""Resumen mensual: cifras exactas por SQL, redacción por IA aprobada o plantilla local (t5)."""

import json
import re
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.formato import cop
from app.modulos.ia import plantillas
from app.modulos.ia.prompts import a_json
from app.modulos.ia.proveedor import PRECIOS, SolicitudIA
from app.modulos.ia.tope import costo_usd, reserva_maxima
from app.modulos.resumenes import hechos
from app.modulos.resumenes.servicio import ESQUEMA
from app.umbrales import umbrales_por_defecto
from pruebas.api.helpers import A
from pruebas.api.helpers_ia import categorias, consumo
from pruebas.api.helpers_t5 import (
    MES,
    aprobadas,
    gasto,
    generar_resumen,
    ingreso,
    previa_resumen,
    redactor,
)
from pruebas.conftest import hacer_cliente

D = Decimal
PLANTILLA_IA = ("En {{mes}} entraron {{ingreso_total}} y salieron {{gasto_total}}, dejando un saldo de "
                "{{balance}}. Lo más pesado fue {{cat_1_nombre}} con {{cat_1_total}}.")


@pytest.fixture
def datos(cliente, cuenta):
    """Septiembre y octubre con categorías, una sin categoría y un reembolso."""
    cats = categorias(cliente)
    ingreso(cliente, cuenta, "2026-09", "2000000.00")
    gasto(cliente, cuenta, "2026-09", "400000.00", cats["Alimentación"])
    gasto(cliente, cuenta, "2026-09", "100000.50", cats["Transporte"])
    ingreso(cliente, cuenta, MES, "3000000.00")
    gasto(cliente, cuenta, MES, "500000.25", cats["Alimentación"])
    gasto(cliente, cuenta, MES, "75000.00", cats["Transporte"])
    gasto(cliente, cuenta, MES, "30000.00", descripcion="SIN CLASIFICAR XYZ")
    return cats


@pytest.fixture
def cuenta_ia(cliente_ia):
    return cliente_ia.post(f"{A}/cuentas", json={"nombre": "Principal", "tipo": "ahorros"}).json()


@pytest.fixture
def datos_ia(cliente_ia, cuenta_ia):
    cats = categorias(cliente_ia)
    ingreso(cliente_ia, cuenta_ia, "2026-09", "2000000.00")
    gasto(cliente_ia, cuenta_ia, "2026-09", "400000.00", cats["Alimentación"])
    ingreso(cliente_ia, cuenta_ia, MES, "3000000.00")
    gasto(cliente_ia, cuenta_ia, MES, "500000.25", cats["Alimentación"])
    gasto(cliente_ia, cuenta_ia, MES, "75000.00", cats["Transporte"])
    return cats


def leer(c, mes=MES):
    r = c.get(f"{A}/resumenes/{mes}")
    assert r.status_code == 200, r.text
    return r.json()


# -- cifras -----------------------------------------------------------------------------------
def test_get_sin_generar_trae_las_cifras_exactas_y_ningun_texto(cliente, datos):
    r = leer(cliente)
    assert (r["estado"], r["texto"], r["origen"], r["desactualizado"]) == ("sin_generar", None, None, False)
    d = r["datos"]
    assert (d["ingreso"], d["gasto"], d["balance"]) == ("3000000.00", "605000.25", "2394999.75")
    assert d["mes_anterior"] == "2026-09" and d["parcial"] is False
    assert d["comparacion"]["gasto"] == {"anterior": "500000.50", "diferencia": "104999.75", "porcentaje": "21.0"}
    assert [c["nombre"] for c in d["categorias"]] == ["Alimentación", "Transporte", "Sin categoría"]
    assert d["categorias"][0]["gasto"] == "500000.25" and d["categorias"][0]["diferencia"] == "100000.25"


def test_cifras_coinciden_con_una_suma_independiente_en_decimal(cliente, datos):
    d = leer(cliente)["datos"]
    todos = cliente.get(f"{A}/transacciones", params={"limite": 200}).json()["items"]
    mes = [t for t in todos if t["fecha"].startswith(MES)]
    assert D(d["ingreso"]) == sum(D(t["importe"]) for t in mes if t["tipo"] == "ingreso")
    assert D(d["gasto"]) == -sum(D(t["importe"]) for t in mes if t["tipo"] == "gasto")
    assert D(d["balance"]) == D(d["ingreso"]) - D(d["gasto"])


def test_generar_sin_ia_cada_cifra_del_texto_viene_de_datos(cliente, datos):
    r = generar_resumen(cliente)
    assert r.status_code == 200, r.text
    r = r.json()
    d = r["datos"]
    assert (r["origen"], r["estado"], r["ia_estado"]) == ("plantilla", "vigente", None)
    t = r["texto"].replace(" ", " ")
    for cifra in (d["ingreso"], d["gasto"], d["balance"], d["comparacion"]["gasto"]["diferencia"]):
        assert cop(cifra).replace(" ", " ") in t, (cifra, t)
    assert "octubre de 2026" in t and "septiembre de 2026" in t
    assert "{{" not in t
    assert "subió" in t and "Alimentación" in t and "Sin categoría" in t
    assert leer(cliente)["texto"] == r["texto"]  # GET devuelve lo guardado


def test_texto_sin_ia_pasa_el_mismo_validador_que_la_ia(cliente, datos):
    d = leer(cliente)["datos"]
    p = hechos.plantilla_local(d)
    perm = set(hechos.valores(d))
    plantillas.validar_plantilla(p, perm, hechos.OBLIGATORIOS, umbrales_por_defecto().numerales,
                                 max_caracteres=700)


def test_mes_sin_movimientos_responde_409_y_no_inventa_cifras(cliente, cuenta):
    r = leer(cliente, "2026-05")
    assert r["datos"]["tiene_datos"] is False and r["estado"] == "sin_generar"
    r2 = generar_resumen(cliente, "2026-05")
    assert r2.status_code == 409 and r2.json()["codigo"] == "mes_sin_datos"


def test_mes_invalido(cliente):
    assert cliente.get(f"{A}/resumenes/2026-13").status_code == 422
    assert cliente.get(f"{A}/resumenes/1999-01").status_code == 422


# -- desactualizado ---------------------------------------------------------------------------
def test_cambiar_un_movimiento_marca_desactualizado_y_regenerar_lo_corrige(cliente, cuenta, datos):
    antes = generar_resumen(cliente).json()
    assert antes["estado"] == "vigente"
    nuevo = gasto(cliente, cuenta, MES, "1000.00", datos["Transporte"])
    r = leer(cliente)
    assert (r["estado"], r["desactualizado"]) == ("desactualizado", True)
    assert r["datos"]["gasto"] == "605000.25"  # el texto guardado conserva SUS cifras
    cliente.delete(f"{A}/transacciones/{nuevo['id']}")  # anular vuelve a las cifras guardadas
    assert leer(cliente)["estado"] == "vigente"
    gasto(cliente, cuenta, MES, "2000.00", datos["Transporte"])
    nuevo = generar_resumen(cliente).json()
    assert nuevo["estado"] == "vigente" and nuevo["datos"]["gasto"] == "607000.25"


def test_renombrar_una_categoria_marca_desactualizado(cliente, datos):
    generar_resumen(cliente)
    cid = datos["Alimentación"]
    assert cliente.patch(f"{A}/categorias/{cid}", json={"nombre": "Comida"}).status_code == 200
    assert leer(cliente)["estado"] == "desactualizado"


def test_get_no_escribe_ni_llama_a_la_ia(cliente_ia, datos_ia, ia_falsa, motor_prop):
    leer(cliente_ia)
    previa_resumen(cliente_ia)
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT count(*) FROM resumenes")).scalar() == 0
    assert ia_falsa.solicitudes == []


def test_mes_en_curso_es_parcial_y_se_dice(cliente, cuenta):
    from app.modulos.tablero.servicio import hoy

    h = hoy()
    mes = h.strftime("%Y-%m")
    ingreso(cliente, cuenta, mes, "1000000.00", dia=1)
    gasto(cliente, cuenta, mes, "10000.00", dia=1)
    r = generar_resumen(cliente, mes).json()
    assert r["datos"]["parcial"] is True
    assert "parciales" in r["texto"] and "Hasta ahora" in r["texto"]


# -- IA: previa, aprobación y minimización ----------------------------------------------------
def test_ia_apagada_por_defecto_previa_vacia_y_generar_usa_plantilla(cliente, datos):
    p = previa_resumen(cliente)
    assert p["ia_estado"] == "deshabilitada" and p["solicitudes"] == [] and p["ia_motivo"] == "ia_apagada"
    r = generar_resumen(cliente, usar_ia=True, aprobadas_=["x"]).json()
    assert (r["origen"], r["ia_estado"]) == ("plantilla", "deshabilitada")


def test_previa_muestra_exactamente_lo_que_sale_y_no_lleva_importes(cliente_ia, datos_ia, ia_falsa):
    ia_falsa.por_defecto = redactor(PLANTILLA_IA)
    p = previa_resumen(cliente_ia)
    assert p["ia_estado"] is None and len(p["solicitudes"]) == 1
    s = p["solicitudes"][0]
    assert generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(p)).status_code == 200
    enviado = ia_falsa.solicitudes[0]
    assert json.loads(enviado.usuario) == s["entrada"]  # exactamente lo mostrado
    assert enviado.sistema == s["sistema"]
    assert enviado.max_tokens == 1500 and enviado.modelo == "claude-haiku-5-5"
    crudo = enviado.usuario + enviado.sistema
    sin_marcadores = re.sub(r"cat_\d", "cat_n", enviado.usuario)
    assert not any(ch.isdigit() for ch in sin_marcadores)  # ni cifras ni fechas
    for prohibido in ("Alimentación", "Transporte", "3000000", "500000", "2026", "COMPRA", "Principal"):
        assert prohibido not in crudo
    assert s["entrada"]["hechos"]["gasto"] == "sube"
    assert set(s["entrada"]["marcadores_obligatorios"]) <= set(s["entrada"]["marcadores_permitidos"])


def test_sin_aprobacion_no_sale_nada(cliente_ia, datos_ia, ia_falsa):
    r = generar_resumen(cliente_ia, usar_ia=True)
    assert r.status_code == 409 and r.json()["codigo"] == "aprobacion_invalida"
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=["0" * 64])
    assert r.status_code == 409
    assert ia_falsa.solicitudes == []


def test_si_cambian_los_datos_la_aprobacion_vieja_no_sirve(cliente_ia, cuenta_ia, datos_ia, ia_falsa):
    # los hechos cualitativos cambian cuando el gasto deja de subir
    ia_falsa.por_defecto = redactor(PLANTILLA_IA)
    p = previa_resumen(cliente_ia)
    gasto(cliente_ia, cuenta_ia, "2026-09", "900000.00", datos_ia["Alimentación"])  # ahora el gasto baja
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(p))
    assert r.status_code == 409 and ia_falsa.solicitudes == []


def test_texto_de_la_ia_se_sustituye_con_cifras_exactas(cliente_ia, datos_ia, ia_falsa):
    ia_falsa.por_defecto = redactor(PLANTILLA_IA)
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_resumen(cliente_ia))).json()
    assert (r["origen"], r["ia_estado"], r["estado"]) == ("ia", "usada", "vigente")
    t = r["texto"].replace(" ", " ")
    assert t == ("En octubre de 2026 entraron $ 3.000.000 y salieron $ 575.000,25, dejando un saldo de "
                 "$ 2.424.999,75. Lo más pesado fue Alimentación con $ 500.000,25.")
    guardado = cliente_ia
    assert leer(guardado)["texto"] == r["texto"]


def test_respuesta_repetida_sale_de_la_cache_sin_nueva_llamada(cliente_ia, datos_ia, ia_falsa):
    ia_falsa.por_defecto = redactor(PLANTILLA_IA)
    ap = aprobadas(previa_resumen(cliente_ia))
    generar_resumen(cliente_ia, usar_ia=True, aprobadas_=ap)
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=ap).json()
    assert r["ia_estado"] == "cache" and r["origen"] == "ia" and len(ia_falsa.solicitudes) == 1


def test_respuesta_ia_enlazada_en_la_base(cliente_ia, datos_ia, ia_falsa, motor_prop):
    ia_falsa.por_defecto = redactor(PLANTILLA_IA)
    generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_resumen(cliente_ia)))
    with motor_prop.connect() as c:
        fila = c.execute(text("SELECT origen, respuesta_ia_id, datos_hash, plantilla FROM resumenes")).one()
    assert fila.origen == "ia" and fila.respuesta_ia_id is not None and len(fila.datos_hash) == 64
    assert "{{gasto_total}}" in fila.plantilla


@pytest.mark.parametrize("plantilla", [
    "En {{mes}} gastó {{gasto_total}}, ingresó {{ingreso_total}} y su saldo fue {{saldo}}.",   # desconocido
    "En {{mes}} gastó {{gasto_total}} y ingresó {{ingreso_total}}, sin hablar del resto.",   # falta balance
    "En {{mes}} gastó {{gasto_total}}, ingresó {{ingreso_total}} y quedó {{balance}} en 3 rubros.",  # dígito
    "En {{mes}} gastó {{gasto_total}}, ingresó {{ingreso_total}} y quedó {{balance}} (más del diez por ciento).",
    "En {{mes}} gastó {{gasto_total}}, ingresó {{ingreso_total}} y quedó {{balance}}: <b>ojo</b>.",
    "En {{mes}} gastó {{gasto_total}}, ingresó {{ingreso_total}} y quedó {{balance}} mucho %.",
    "En {{mes}} gastó {{gasto_total}} y ingresó {{ingreso_total}} y quedó {{balance}} y {{cat_9_total}}.",
])
def test_plantilla_invalida_de_la_ia_cae_a_la_plantilla_local(cliente_ia, datos_ia, ia_falsa, plantilla):
    ia_falsa.por_defecto = redactor(plantilla)
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_resumen(cliente_ia))).json()
    assert (r["origen"], r["ia_estado"]) == ("plantilla", "respuesta_invalida")
    assert "{{" not in r["texto"] and "$" in r["texto"]


@pytest.mark.parametrize("respuesta", ["no es json", json.dumps({"plantilla": "ok", "extra": 1}),
                                       json.dumps({"otra": "cosa"}), json.dumps([1])])
def test_json_malo_de_la_ia_cae_a_la_plantilla_local(cliente_ia, datos_ia, ia_falsa, respuesta):
    ia_falsa.por_defecto = lambda s: respuesta
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_resumen(cliente_ia))).json()
    assert (r["origen"], r["ia_estado"]) == ("plantilla", "respuesta_invalida")


def test_fallo_del_proveedor_cae_a_plantilla_con_no_disponible(cliente_ia, datos_ia, ia_falsa):
    from app.modulos.ia.proveedor import ErrorProveedor

    ia_falsa.por_defecto = lambda s: ErrorProveedor("conexion", seguro=False)
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_resumen(cliente_ia))).json()
    assert (r["origen"], r["ia_estado"]) == ("plantilla", "no_disponible")


def test_nombre_de_categoria_con_html_se_escapa_y_nunca_se_envia(cliente_ia, cuenta_ia, ia_falsa):
    cid = cliente_ia.post(f"{A}/categorias", json={"nombre": "Ropa <b>&</b> más", "naturaleza": "gasto"}).json()["id"]
    ingreso(cliente_ia, cuenta_ia, MES, "1000000.00")
    gasto(cliente_ia, cuenta_ia, MES, "50000.00", cid)
    ia_falsa.por_defecto = redactor(PLANTILLA_IA)
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_resumen(cliente_ia))).json()
    assert "<b>" not in r["texto"] and "&lt;b&gt;&amp;&lt;/b&gt;" in r["texto"]
    assert "Ropa" not in ia_falsa.solicitudes[0].usuario


# -- tope y estados ---------------------------------------------------------------------------
def test_tope_que_no_alcanza_usa_plantilla_y_no_sale_nada(limpia, ia_falsa, motor_prop):
    c = hacer_cliente(limpia, proveedor_ia=ia_falsa, ia_habilitada=True, ia_tope_usd_mensual="0.0001")
    try:
        cuenta = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        ingreso(c, cuenta, MES, "1000000.00")
        gasto(c, cuenta, MES, "10000.00")
        ia_falsa.por_defecto = redactor(PLANTILLA_IA)
        r = generar_resumen(c, usar_ia=True, aprobadas_=aprobadas(previa_resumen(c))).json()
        assert (r["origen"], r["ia_estado"]) == ("plantilla", "tope_agotado") and ia_falsa.solicitudes == []
    finally:
        c.__exit__(None, None, None)


def test_aviso_al_80_y_tope_agotado_en_la_previa(limpia, ia_falsa):
    c0 = hacer_cliente(limpia, proveedor_ia=ia_falsa, ia_habilitada=True)
    cuenta = c0.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
    ingreso(c0, cuenta, MES, "1000000.00")
    gasto(c0, cuenta, MES, "10000.00")
    gasto(c0, cuenta, "2026-09", "10000.00")
    s = previa_resumen(c0)["solicitudes"][0]
    c0.__exit__(None, None, None)
    sol = SolicitudIA("resumen", "claude-haiku-5-5", s["sistema"], a_json(s["entrada"]), ESQUEMA, 1500)
    p_in, p_out = PRECIOS["claude-haiku-5-5"]
    reserva = reserva_maxima(sol.bytes_totales(), 1500, p_in, p_out)
    tokens_entrada = int((reserva * D("0.9") - D(1500) * p_out / 1_000_000) * 1_000_000 / p_in)
    costo = costo_usd(tokens_entrada, 1500, p_in, p_out)
    assert costo <= reserva
    ia_falsa.tokens_entrada, ia_falsa.tokens_salida = tokens_entrada, 1500
    tope = (costo / D("0.8")).quantize(D("0.00000001"), rounding="ROUND_DOWN")
    c = hacer_cliente(limpia, proveedor_ia=ia_falsa, ia_habilitada=True, ia_tope_usd_mensual=str(tope))
    try:
        ia_falsa.por_defecto = redactor(PLANTILLA_IA)
        p = previa_resumen(c)
        assert p["aviso_80"] is False and p["porcentaje_usado"] == 0
        generar_resumen(c, usar_ia=True, aprobadas_=aprobadas(p))
        p2 = previa_resumen(c)
        assert (p2["aviso_80"], p2["porcentaje_usado"], p2["ia_estado"]) == (True, 80, None)
        assert D(consumo(c)["gastado_usd"]) == costo
        # otro mes = otra entrada: la segunda reserva ya no cabe en el tope
        r = generar_resumen(c, "2026-09", usar_ia=True, aprobadas_=aprobadas(previa_resumen(c, "2026-09")))
        assert r.json()["ia_estado"] == "tope_agotado" and r.json()["origen"] == "plantilla"
        assert len(ia_falsa.solicitudes) == 1
    finally:
        c.__exit__(None, None, None)


# -- aislamiento ------------------------------------------------------------------------------
def test_aislamiento_entre_usuarios(cliente, cliente_b, datos):
    generar_resumen(cliente)
    r = leer(cliente_b)
    assert r["estado"] == "sin_generar" and r["datos"]["tiene_datos"] is False
    assert generar_resumen(cliente_b).status_code == 409
    assert leer(cliente)["estado"] == "vigente"
