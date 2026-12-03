"""Principio: nada sale hacia la IA sin una lista explícita de textos (y categorías) que el
usuario vio y aprobó, en TODAS las rutas. Más privacidad (palabras ocultas) y previa completa."""

import json
import re

import pytest
from sqlalchemy import text

from pruebas.api.helpers import A, confirmar, crear_perfil, previa
from pruebas.api.helpers_ia import (
    aprobacion,
    aprobar_importacion,
    categorias,
    clasificador,
    crear_tx,
    tx,
)
from pruebas.datos.csvs import csv_signo


@pytest.fixture
def cuenta_ia(cliente_ia):
    return cliente_ia.post(f"{A}/cuentas", json={"nombre": "Principal", "tipo": "ahorros"}).json()


def pedir(c, ids, **cuerpo):
    return c.post(f"{A}/clasificacion/ejecutar", json={"ids": ids, **cuerpo})


def enviados(falsa):
    return [i["texto"] for s in falsa.solicitudes for i in json.loads(s.usuario)["items"]]


# ------------------------------------------------------------------ ejecutar exige aprobación


def test_ejecutar_con_ia_exige_textos_y_categorias(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    t = crear_tx(c, cuenta_ia, "Tienda Aprobada")["id"]
    aprob = aprobacion(c, [t])
    assert aprob["textos"] and aprob["categorias"]
    for cuerpo in ({}, {"textos": aprob["textos"]}, {"categorias": aprob["categorias"]},
                   {"textos": None, "categorias": None}):
        r = pedir(c, [t], usar_ia=True, **cuerpo)
        assert r.status_code == 422 and r.json()["codigo"] == "validacion", cuerpo
    assert ia_falsa.solicitudes == []
    # lista vacía = no enviar nada (y no es un error)
    r = pedir(c, [t], usar_ia=True, textos=[], categorias=[])
    assert r.status_code == 200 and r.json()["textos_enviados"] == 0 and r.json()["ia_estado"] is None
    assert ia_falsa.solicitudes == []
    # formas inválidas
    malo = {"texto": "X", "naturaleza": "transferencia"}
    assert pedir(c, [t], usar_ia=True, textos=[malo], categorias=[]).status_code == 422
    assert pedir(c, [t], usar_ia=True, textos=[{"texto": "X"}], categorias=[]).status_code == 422
    assert pedir(c, [t], usar_ia=True, textos=[{"texto": "X" * 81, "naturaleza": "gasto"}],
                 categorias=[]).status_code == 422


def test_sin_usar_ia_no_se_exige_nada_ni_se_envia(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    t = crear_tx(c, cuenta_ia, "Tienda Libre")["id"]
    r = pedir(c, [t])           # usar_ia=false con la IA activa: no es «deshabilitada»
    assert r.status_code == 200 and r.json()["ia_estado"] is None
    r = pedir(c, [t], usar_ia=False, textos=[{"texto": "TIENDA LIBRE", "naturaleza": "gasto"}],
              categorias=aprobacion(c, [t])["categorias"])
    assert r.json()["ia_estado"] is None and ia_falsa.solicitudes == []


def test_solo_sale_lo_aprobado_y_con_la_lista_completa_de_categorias(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    ia_falsa.por_defecto = clasificador({})
    a, b = crear_tx(c, cuenta_ia, "Tienda Uno")["id"], crear_tx(c, cuenta_ia, "Tienda Dos")["id"]
    aprob = aprobacion(c, [a, b])
    # naturaleza equivocada: no coincide con el texto saneado de un gasto
    r = pedir(c, [a, b], usar_ia=True, categorias=aprob["categorias"],
              textos=[{"texto": "TIENDA UNO", "naturaleza": "ingreso"}])
    assert r.json()["textos_enviados"] == 0
    # categorías incompletas: la lista que acompaña al texto no fue aprobada entera
    r = pedir(c, [a, b], usar_ia=True, textos=aprob["textos"], categorias=aprob["categorias"][:-1])
    assert r.json()["textos_enviados"] == 0 and ia_falsa.solicitudes == []
    r = pedir(c, [a, b], usar_ia=True, categorias=aprob["categorias"],
              textos=[t for t in aprob["textos"] if t["texto"] == "TIENDA DOS"])
    assert r.json()["textos_enviados"] == 1 and enviados(ia_falsa) == ["TIENDA DOS"]


def test_texto_aprobado_que_ya_no_coincide_con_las_palabras_ocultas_no_sale(
        cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    ia_falsa.por_defecto = clasificador({})
    t = crear_tx(c, cuenta_ia, "Tienda Jorge Mario")["id"]
    aprob = aprobacion(c, [t])
    assert aprob["textos"] == [{"texto": "TIENDA JORGE MARIO", "naturaleza": "gasto"}]
    assert c.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": ["jorge"]}).status_code == 200
    r = pedir(c, [t], usar_ia=True, **aprob)          # lo aprobado ya no es lo saneado vigente
    assert r.json()["textos_enviados"] == 0 and ia_falsa.solicitudes == []
    nueva = aprobacion(c, [t])
    assert nueva["textos"] == [{"texto": "TIENDA MARIO", "naturaleza": "gasto"}]
    assert pedir(c, [t], usar_ia=True, **nueva).json()["textos_enviados"] == 1
    assert enviados(ia_falsa) == ["TIENDA MARIO"]


# ---------------------------------------------------------------------------------- importación


def csv_tres():
    return csv_signo([("01/03/2026", "COMPRA UNO 123456", "-45.000,00", ""),
                      ("02/03/2026", "COMPRA DOS", "-1.000,00", ""),
                      ("03/03/2026", "COMPRA TRES", "-2.000,00", "")])


def test_confirmar_sin_lista_aprobada_no_envia_nada(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    ia_falsa.por_defecto = clasificador({})
    imp = previa(c, cuenta_ia, crear_perfil(c), csv_tres())
    r = confirmar(c, imp["id"])
    assert r.status_code == 200 and r.json()["nuevas"] == 3
    assert ia_falsa.solicitudes == []
    resumen = json.loads(r.headers["X-Clasificacion"])
    assert resumen["ia_estado"] is None and resumen["textos_enviados"] == 0


def test_confirmar_envia_solo_los_aprobados_y_enviar_ia_false_manda(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    ia_falsa.por_defecto = clasificador({})
    imp = previa(c, cuenta_ia, crear_perfil(c), csv_tres())
    cuerpo = aprobar_importacion(c, imp["id"], excepto=(2,))      # el usuario desmarcó «DOS»
    assert [t["texto"] for t in cuerpo["textos_ia"]] == ["COMPRA UNO", "COMPRA TRES"]
    # aunque «TRES» esté en la lista, enviar_ia=false de la fila gana
    assert c.patch(f"{A}/importaciones/{imp['id']}/filas/3", json={"enviar_ia": False}).status_code == 200
    assert confirmar(c, imp["id"], **cuerpo).status_code == 200
    assert enviados(ia_falsa) == ["COMPRA UNO"]


def test_confirmar_descarta_textos_que_no_coinciden_con_el_saneado_vigente(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    ia_falsa.por_defecto = clasificador({})
    imp = previa(c, cuenta_ia, crear_perfil(c), csv_tres())
    cuerpo = aprobar_importacion(c, imp["id"])
    c.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": ["tres"]})   # cambia tras la previa
    assert confirmar(c, imp["id"], **cuerpo).status_code == 200
    assert sorted(enviados(ia_falsa)) == ["COMPRA DOS", "COMPRA UNO"]
    assert c.post(f"{A}/importaciones/{imp['id']}/confirmar", json={"textos_ia": [
        {"texto": "X" * 81, "naturaleza": "gasto"}]}).status_code in (409, 422)


# ------------------------------------------------- la previa muestra TODO lo que sale (§9)


def test_todo_el_contenido_variable_recibido_aparece_en_la_previa(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    ia_falsa.por_defecto = clasificador({})
    ids = [crear_tx(c, cuenta_ia, d)["id"] for d in ("Tienda Alfa", "Droguería Beta 99887766")]
    ids.append(crear_tx(c, cuenta_ia, "Empresa Gamma", importe="50000.00")["id"])
    p = c.post(f"{A}/clasificacion/previa", json={"ids": ids}).json()
    assert p["items"] and p["categorias"]
    r = pedir(c, ids, usar_ia=True, **aprobacion(c, ids))
    assert r.json()["textos_enviados"] == 3
    mostrado_textos = {(i["naturaleza"], i["texto"]) for i in p["items"]}
    mostrado_cats = {(x["naturaleza"], x["nombre"]) for x in p["categorias"]}
    assert ia_falsa.solicitudes
    for s in ia_falsa.solicitudes:
        e = json.loads(s.usuario)
        assert set(e) == {"naturaleza", "categorias", "items"}
        assert all(set(i) == {"item", "texto"} for i in e["items"])
        assert all((e["naturaleza"], i["texto"]) in mostrado_textos for i in e["items"])
        assert all((e["naturaleza"], k["nombre"]) in mostrado_cats for k in e["categorias"])
        assert all(set(k) == {"codigo", "nombre"} for k in e["categorias"])
        assert re.fullmatch(r"[TC]\d+", e["items"][0]["item"] if e["items"] else "T1")


def test_categorias_con_datos_sensibles_no_salen_ni_se_muestran(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    c.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": ["maría", "P.E.D.R.O"]})
    for nombre in ("Viaje de María", "Cuenta 1234 5678", "Pagos info@mail.com", "Ver www.mis-gastos.com",
                   "Gastos de Pedro", "Mercado limpio"):
        assert c.post(f"{A}/categorias", json={"nombre": nombre, "naturaleza": "gasto"}).status_code == 201
    ia_falsa.por_defecto = clasificador({})
    t = crear_tx(c, cuenta_ia, "Tienda Sana")["id"]
    p = c.post(f"{A}/clasificacion/previa", json={"ids": [t]}).json()
    nombres = {x["nombre"] for x in p["categorias"]}
    assert "Mercado limpio" in nombres and "Alimentación" in nombres
    assert not nombres & {"Viaje de María", "Cuenta 1234 5678", "Pagos info@mail.com",
                          "Ver www.mis-gastos.com", "Gastos de Pedro"}
    assert p["categorias_omitidas"] == 5
    assert pedir(c, [t], usar_ia=True, **aprobacion(c, [t])).json()["textos_enviados"] == 1
    enviadas = {k["nombre"] for s in ia_falsa.solicitudes for k in json.loads(s.usuario)["categorias"]}
    assert enviadas == nombres
    cats_import = c.get(f"{A}/clasificacion/categorias-envio").json()
    assert cats_import["categorias_omitidas"] == 5
    assert {x["nombre"] for x in cats_import["categorias"] if x["naturaleza"] == "gasto"} == nombres


# ------------------------------------------------------------------------ palabras ocultas


def test_privacidad_validacion_y_normalizacion(cliente):
    assert cliente.get(f"{A}/ajustes/privacidad").json() == {"palabras_ocultar": []}
    r = cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": [
        "  María  ", "maria", "MARÍA", "Juan Pérez", "juan  perez", "ab"]})
    assert r.status_code == 200 and r.json()["palabras_ocultar"] == ["María", "Juan Pérez", "ab"]
    assert cliente.get(f"{A}/ajustes/privacidad").json() == r.json()
    for malo in (["a"], [" a "], ["x" * 61], [""], ["   "], [f"p{i:03d}" for i in range(101)], "texto", [1]):
        assert cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": malo}).status_code == 422, malo
    assert cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": ["x" * 60]}).status_code == 200
    ok = [f"pa{i:03d}" for i in range(100)]
    assert cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": ok}).status_code == 200
    assert cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": [], "otro": 1}).status_code == 422
    assert cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": []}).json() == {
        "palabras_ocultar": []}


def test_privacidad_exige_origen_y_cabecera_y_es_por_usuario(cliente, cliente_b):
    cuerpo = {"palabras_ocultar": ["secreto"]}
    sin_cab = cliente.put(f"{A}/ajustes/privacidad", json=cuerpo, headers={"X-App-Request": ""})
    assert sin_cab.status_code == 403
    mal_origen = cliente.put(f"{A}/ajustes/privacidad", json=cuerpo, headers={"Origin": "http://evil.example"})
    assert mal_origen.status_code == 403
    assert cliente.get(f"{A}/ajustes/privacidad").json()["palabras_ocultar"] == []
    assert cliente.put(f"{A}/ajustes/privacidad", json=cuerpo).status_code == 200
    assert cliente_b.get(f"{A}/ajustes/privacidad").json()["palabras_ocultar"] == []
    cliente_b.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": ["otra"]})
    assert cliente.get(f"{A}/ajustes/privacidad").json()["palabras_ocultar"] == ["secreto"]


# --------------------------------------------------------------------------- otros menores


def test_previa_con_sobrecosto_dice_bloqueada(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    c = cliente_ia
    t = crear_tx(c, cuenta_ia, "Tienda Cara")["id"]
    ia_falsa.tokens_salida = 50_000
    ia_falsa.por_defecto = clasificador({})
    assert pedir(c, [t], usar_ia=True, **aprobacion(c, [t])).json()["ia_estado"] == "usada"
    t2 = crear_tx(c, cuenta_ia, "Tienda Nueva", fecha="2026-11-12")["id"]
    p = c.post(f"{A}/clasificacion/previa", json={"ids": [t2]}).json()
    assert p["ia_estado"] == "bloqueada" and p["items"] == [] and p["categorias"] == []


def test_prefijo_y_contiene_tratan_porcentaje_y_guion_bajo_como_literales(cliente, cuenta):
    cats = categorias(cliente)
    for tipo, patron, cat in (("contiene", "100% ALGODON", "Ropa"), ("prefijo", "A_B", "Salud"),
                              ("contiene", "50_OFF", "Servicios")):
        assert cliente.post(f"{A}/reglas", json={"categoria_id": cats[cat], "tipo_patron": tipo,
                                                 "patron": patron}).status_code == 201
    casos = {"Camisa 100% algodon": "Ropa", "Camisa 1005 algodon": None, "Camisa 100 ALGODON": None,
             "A_B tienda": "Salud", "AXB tienda": None, "A%B tienda": None,
             "Oferta 50_OFF hoy": "Servicios", "Oferta 50XOFF hoy": None}
    for desc, esperado in casos.items():
        t = crear_tx(cliente, cuenta, desc)
        assert t["categoria_id"] == (cats[esperado] if esperado else None), desc
    assert tx(cliente, crear_tx(cliente, cuenta, "Camisa 100% algodon")["id"])["origen_categoria"] == "regla"


def test_http_504_ambiguo_es_incierto_con_reserva_completa(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    from decimal import Decimal

    from app.modulos.ia.proveedor import ErrorProveedor

    c = cliente_ia
    t = crear_tx(c, cuenta_ia, "Tienda Lenta")["id"]
    ia_falsa.por_defecto = lambda s: ErrorProveedor("http_504", seguro=False, reintentable=True)
    r = pedir(c, [t], usar_ia=True, **aprobacion(c, [t]))
    assert r.json()["ia_estado"] == "no_disponible" and len(ia_falsa.solicitudes) == 2
    with motor_prop.connect() as con:
        filas = con.execute(text("SELECT estado, reserva_usd FROM consumo_ia ORDER BY creado_en")).all()
        gastado = con.execute(text("SELECT gastado_usd FROM consumo_ia_mensual")).scalar_one()
    assert [f[0] for f in filas] == ["incierto", "incierto"]
    assert gastado == sum((f[1] for f in filas), Decimal(0))


def test_palabra_oculta_sin_dos_alfanumericos_tras_normalizar_es_422(cliente):
    for malo in ("..", "a.", "-_", " . ", "​a​", "!?", "a ·"):
        r = cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": [malo]})
        assert r.status_code == 422, malo
    assert cliente.put(f"{A}/ajustes/privacidad", json={"palabras_ocultar": ["a.b", "1-2"]}).status_code == 200
    # tampoco se puede colar una mala entre buenas
    assert cliente.put(f"{A}/ajustes/privacidad",
                       json={"palabras_ocultar": ["Ana", ".."]}).status_code == 422
    assert cliente.get(f"{A}/ajustes/privacidad").json()["palabras_ocultar"] == ["a.b", "1-2"]


def test_ejecutar_informa_los_textos_omitidos_por_falta_de_aprobacion(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    ia_falsa.por_defecto = clasificador({})
    ids = [crear_tx(c, cuenta_ia, d)["id"] for d in ("Tienda Uno", "Tienda Dos", "Tienda Tres")]
    aprob = aprobacion(c, ids)
    r = pedir(c, ids, usar_ia=True, categorias=aprob["categorias"],
              textos=[t for t in aprob["textos"] if t["texto"] == "TIENDA UNO"]).json()
    assert (r["textos_enviados"], r["textos_omitidos"]) == (1, 2)
    r = pedir(c, ids, usar_ia=True, textos=[], categorias=[]).json()
    assert (r["textos_enviados"], r["textos_omitidos"]) == (0, 2)   # «Uno» ya está en la caché
    r = pedir(c, ids, usar_ia=False).json()
    assert r["textos_omitidos"] == 0


def test_confirmar_sin_lista_informa_textos_omitidos_y_no_envia(cliente_ia, cuenta_ia, ia_falsa):
    c = cliente_ia
    imp = previa(c, cuenta_ia, crear_perfil(c), csv_tres())
    r = confirmar(c, imp["id"])
    resumen = json.loads(r.headers["X-Clasificacion"])
    assert resumen["textos_omitidos"] == 3 and resumen["textos_enviados"] == 0
    assert ia_falsa.solicitudes == []
