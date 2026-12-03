"""Reglas, correcciones y clasificación al guardar (arquitectura §6). Sin IA."""

import json
from uuid import uuid4

from pruebas.api.helpers import A, confirmar, crear_perfil, previa, transacciones
from pruebas.api.helpers_ia import categorias, crear_tx, tx
from pruebas.datos.csvs import csv_signo


def regla(c, cats, nombre_cat, tipo, patron, **extra):
    r = c.post(f"{A}/reglas", json={"categoria_id": cats[nombre_cat], "tipo_patron": tipo,
                                    "patron": patron, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def test_crud_de_reglas_y_normalizacion_del_patron(cliente):
    cats = categorias(cliente)
    r = regla(cliente, cats, "Transporte", "contiene", "Uber Viaje 123456")
    assert r["patron"] == "UBER VIAJE" and r["origen"] == "usuario" and r["naturaleza"] == "gasto"
    assert r["prioridad"] == 100 and r["activa"] and r["aplicadas"] == 0
    dup = cliente.post(f"{A}/reglas", json={"categoria_id": cats["Ropa"], "tipo_patron": "contiene",
                                            "patron": "uber viaje"})
    assert dup.status_code == 409 and dup.json()["codigo"] == "regla_duplicada"
    lista = cliente.get(f"{A}/reglas").json()["items"]
    assert [x["id"] for x in lista] == [r["id"]]
    p = cliente.patch(f"{A}/reglas/{r['id']}", json={"prioridad": 5, "activa": False,
                                                      "categoria_id": cats["Ropa"]})
    assert p.status_code == 200 and p.json()["prioridad"] == 5 and not p.json()["activa"]
    assert cliente.patch(f"{A}/reglas/{r['id']}", json={"patron": None}).status_code == 422
    assert cliente.delete(f"{A}/reglas/{r['id']}").status_code == 204
    assert cliente.get(f"{A}/reglas").json()["items"] == []
    assert cliente.delete(f"{A}/reglas/{r['id']}").status_code == 404


def test_validaciones_de_reglas(cliente):
    cats = categorias(cliente)
    base = {"categoria_id": cats["Ropa"], "tipo_patron": "exacto", "patron": "ZARA"}
    assert cliente.post(f"{A}/reglas", json={**base, "categoria_id": str(uuid4())}).status_code == 404
    assert cliente.post(f"{A}/reglas", json={**base, "patron": "1234 5678"}).json()["codigo"] \
        == "patron_invalido"
    assert cliente.post(f"{A}/reglas", json={**base, "tipo_patron": "regex"}).status_code == 422
    assert cliente.post(f"{A}/reglas", json={**base, "extra": 1}).status_code == 422
    cliente.patch(f"{A}/categorias/{cats['Ropa']}", json={"activa": False})
    assert cliente.post(f"{A}/reglas", json=base).json()["codigo"] == "categoria_inactiva"


def test_movimiento_manual_se_clasifica_con_reglas_al_guardar(cliente, cuenta):
    cats = categorias(cliente)
    regla(cliente, cats, "Transporte", "exacto", "UBER TRIP")
    regla(cliente, cats, "Alimentación", "prefijo", "RAPPI")
    regla(cliente, cats, "Ropa", "contiene", "ZARA")
    for desc, cat, conf in (("Uber Trip 99887", "Transporte", "1.000"), ("Rappi Pedido", "Alimentación", "0.950"),
                            ("Compra ZARA centro", "Ropa", "0.900")):
        t = crear_tx(cliente, cuenta, desc)
        assert (t["categoria_id"], t["origen_categoria"], t["confianza"]) == (cats[cat], "regla", conf), desc
        assert t["regla_id"] is not None
    sin = crear_tx(cliente, cuenta, "Compra desconocida")
    assert sin["categoria_id"] is None and sin["origen_categoria"] == "ninguno"
    # una categoría elegida a mano nunca se sobrescribe
    m = crear_tx(cliente, cuenta, "Uber Trip", categoria_id=cats["Salud"])
    assert (m["categoria_id"], m["origen_categoria"], m["confianza"]) == (cats["Salud"], "manual", "1.000")
    # un ingreso no usa reglas de gasto
    ing = crear_tx(cliente, cuenta, "Uber Trip", importe="5000.00")
    assert ing["tipo"] == "ingreso" and ing["categoria_id"] is None


def test_regla_inactiva_o_de_categoria_inactiva_no_se_aplica(cliente, cuenta):
    cats = categorias(cliente)
    r = regla(cliente, cats, "Ropa", "contiene", "ZARA")
    cliente.patch(f"{A}/reglas/{r['id']}", json={"activa": False})
    assert crear_tx(cliente, cuenta, "ZARA")["categoria_id"] is None
    cliente.patch(f"{A}/reglas/{r['id']}", json={"activa": True})
    cliente.patch(f"{A}/categorias/{cats['Ropa']}", json={"activa": False})
    assert crear_tx(cliente, cuenta, "ZARA")["categoria_id"] is None


def test_crear_regla_aplica_a_pendientes_sin_categoria(cliente, cuenta):
    cats = categorias(cliente)
    pend = crear_tx(cliente, cuenta, "Netflix 1234 mensual")
    manual = crear_tx(cliente, cuenta, "Netflix otra", categoria_id=cats["Salud"])
    r = regla(cliente, cats, "Suscripciones", "prefijo", "NETFLIX")
    assert r["aplicadas"] == 1
    assert tx(cliente, pend["id"])["origen_categoria"] == "regla"
    assert tx(cliente, manual["id"])["categoria_id"] == cats["Salud"]
    r2 = regla(cliente, cats, "Ropa", "contiene", "NUNCA", aplicar_pendientes=False)
    assert r2["aplicadas"] == 0


def test_correccion_crea_regla_exacta_y_se_reutiliza(cliente, cuenta):
    cats = categorias(cliente)
    a = crear_tx(cliente, cuenta, "Tienda Don Pepe 123456")
    pendiente = crear_tx(cliente, cuenta, "TIENDA DON PEPE", fecha="2026-11-11")
    otra_clase = crear_tx(cliente, cuenta, "Tienda Don Pepe Express")
    r = cliente.patch(f"{A}/transacciones/{a['id']}", json={"categoria_id": cats["Alimentación"]})
    assert r.status_code == 200 and r.json()["origen_categoria"] == "manual"
    reglas = cliente.get(f"{A}/reglas").json()["items"]
    assert len(reglas) == 1
    assert (reglas[0]["tipo_patron"], reglas[0]["patron"], reglas[0]["origen"]) == (
        "exacto", "TIENDA DON PEPE", "correccion")
    # a pendientes sin categoría con el mismo comercio
    p = tx(cliente, pendiente["id"])
    assert (p["categoria_id"], p["origen_categoria"], p["confianza"]) == (
        cats["Alimentación"], "regla", "1.000")
    assert tx(cliente, otra_clase["id"])["categoria_id"] is None   # otro comercio: exacto no coincide
    # y a futuros (manuales nuevos)
    nuevo = crear_tx(cliente, cuenta, "tienda don pepe 7777777", fecha="2026-11-12")
    assert nuevo["categoria_id"] == cats["Alimentación"] and nuevo["origen_categoria"] == "regla"


def test_corregir_otra_vez_actualiza_la_regla_y_no_toca_lo_ya_clasificado(cliente, cuenta):
    cats = categorias(cliente)
    a = crear_tx(cliente, cuenta, "Cafe Central")
    cliente.patch(f"{A}/transacciones/{a['id']}", json={"categoria_id": cats["Alimentación"]})
    b = crear_tx(cliente, cuenta, "Cafe Central", fecha="2026-11-11")  # clasificado por regla
    assert b["origen_categoria"] == "regla"
    c2 = crear_tx(cliente, cuenta, "Cafe Central", fecha="2026-11-12")
    cliente.patch(f"{A}/transacciones/{c2['id']}", json={"categoria_id": cats["Entretenimiento"]})
    reglas = cliente.get(f"{A}/reglas").json()["items"]
    assert len(reglas) == 1 and reglas[0]["categoria_id"] == cats["Entretenimiento"]
    # b ya estaba clasificado por regla: cambiar la regla no lo cambia solo
    assert tx(cliente, b["id"])["categoria_id"] == cats["Alimentación"]
    # reclasificación explícita
    ids = [b["id"]]
    ya = cliente.post(f"{A}/clasificacion/ejecutar", json={"ids": ids}).json()
    assert ya["procesados"] == 0 and tx(cliente, b["id"])["categoria_id"] == cats["Alimentación"]
    rc = cliente.post(f"{A}/clasificacion/ejecutar", json={"ids": ids, "reclasificar": True}).json()
    assert rc["procesados"] == 1 and rc["por_regla"] == 1 and rc["ia_estado"] == "deshabilitada"
    assert tx(cliente, b["id"])["categoria_id"] == cats["Entretenimiento"]
    # un movimiento manual no se reclasifica jamás
    rm = cliente.post(f"{A}/clasificacion/ejecutar", json={"ids": [a["id"], c2["id"]],
                                                           "reclasificar": True}).json()
    assert rm["procesados"] == 0


def test_recordar_false_no_crea_regla(cliente, cuenta):
    cats = categorias(cliente)
    a = crear_tx(cliente, cuenta, "Panaderia Sol")
    r = cliente.patch(f"{A}/transacciones/{a['id']}",
                      json={"categoria_id": cats["Alimentación"], "recordar": False})
    assert r.status_code == 200 and r.json()["origen_categoria"] == "manual"
    assert cliente.get(f"{A}/reglas").json()["items"] == []


def test_correccion_pisa_regla_de_usuario_con_otra_precedencia(cliente, cuenta):
    cats = categorias(cliente)
    regla(cliente, cats, "Transporte", "contiene", "UBER")
    x = crear_tx(cliente, cuenta, "Uber Trip")
    assert x["categoria_id"] == cats["Transporte"]
    y = crear_tx(cliente, cuenta, "UBER EATS", fecha="2026-11-11")
    cliente.patch(f"{A}/transacciones/{y['id']}", json={"categoria_id": cats["Alimentación"]})
    # «UBER EATS» exacto (corrección) gana a «contiene UBER» (usuario); «UBER TRIP» sigue en Transporte
    assert crear_tx(cliente, cuenta, "Uber Eats")["categoria_id"] == cats["Alimentación"]
    assert crear_tx(cliente, cuenta, "Uber Trip")["categoria_id"] == cats["Transporte"]


def test_borrar_regla_conserva_categoria_de_los_movimientos(cliente, cuenta):
    cats = categorias(cliente)
    r = regla(cliente, cats, "Ropa", "contiene", "ZARA")
    t = crear_tx(cliente, cuenta, "ZARA")
    assert t["regla_id"] == r["id"]
    assert cliente.delete(f"{A}/reglas/{r['id']}").status_code == 204
    t2 = tx(cliente, t["id"])
    assert t2["categoria_id"] == cats["Ropa"] and t2["regla_id"] is None and t2["origen_categoria"] == "regla"


def test_fallo_al_clasificar_no_impide_guardar_el_movimiento(cliente, cuenta, monkeypatch):
    from app.modulos.clasificacion import servicio

    def falla(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(servicio, "aplicar_reglas", falla)
    t = crear_tx(cliente, cuenta, "Cualquier cosa")
    assert t["categoria_id"] is None and len(transacciones(cliente)) == 1


def test_importacion_confirmada_aplica_reglas_y_un_fallo_no_la_deshace(cliente, cuenta, monkeypatch):
    cats = categorias(cliente)
    regla(cliente, cats, "Alimentación", "contiene", "SUPERMERCADO")
    perfil = crear_perfil(cliente)
    contenido = csv_signo([("01/03/2026", "COMPRA SUPERMERCADO NORTE 123456", "-45.000,00", ""),
                           ("02/03/2026", "COMPRA OTRA COSA", "-9.000,00", "")])
    imp = previa(cliente, cuenta, perfil, contenido)
    r = confirmar(cliente, imp["id"])
    assert r.status_code == 200
    resumen = json.loads(r.headers["X-Clasificacion"])
    assert (resumen["procesados"], resumen["por_regla"], resumen["sin_categoria"]) == (2, 1, 1)
    assert resumen["ia_estado"] == "deshabilitada"
    por_desc = {t["descripcion"]: t for t in transacciones(cliente)}
    assert por_desc["COMPRA SUPERMERCADO NORTE 123456"]["origen_categoria"] == "regla"
    assert por_desc["COMPRA OTRA COSA"]["categoria_id"] is None

    from app.modulos.clasificacion import servicio

    def falla(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(servicio, "ejecutar", falla)
    imp2 = previa(cliente, cuenta, perfil, csv_signo([("05/03/2026", "OTRO MOVIMIENTO NUEVO", "-1.000,00", "")]))
    r2 = confirmar(cliente, imp2["id"])
    assert r2.status_code == 200 and r2.json()["estado"] == "confirmada" and r2.json()["nuevas"] == 1
    assert "X-Clasificacion" not in r2.headers
    assert len(transacciones(cliente)) == 3


def test_reglas_y_correcciones_no_cruzan_usuarios(cliente, cliente_b, cuenta):
    cats = categorias(cliente)
    regla(cliente, cats, "Ropa", "contiene", "ZARA")
    cuenta_b = cliente_b.post(f"{A}/cuentas", json={"nombre": "B", "tipo": "ahorros"}).json()
    cat_b = cliente_b.post(f"{A}/categorias", json={"nombre": "Moda", "naturaleza": "gasto"}).json()
    assert cliente_b.get(f"{A}/reglas").json()["items"] == []
    tb = crear_tx(cliente_b, cuenta_b, "ZARA")
    assert tb["categoria_id"] is None  # la regla de A no se aplica a B
    # B no puede usar una categoría de A ni tocar una regla de A
    ra = cliente.get(f"{A}/reglas").json()["items"][0]["id"]
    assert cliente_b.post(f"{A}/reglas", json={"categoria_id": cats["Ropa"], "tipo_patron": "exacto",
                                               "patron": "X"}).status_code == 404
    assert cliente_b.patch(f"{A}/reglas/{ra}", json={"activa": False}).status_code == 404
    assert cliente_b.delete(f"{A}/reglas/{ra}").status_code == 404
    # la corrección de B crea una regla solo de B y no clasifica los movimientos de A
    ta = crear_tx(cliente, cuenta, "Tienda Moda Uno")
    tb2 = crear_tx(cliente_b, cuenta_b, "Tienda Moda Uno")
    cliente_b.patch(f"{A}/transacciones/{tb2['id']}", json={"categoria_id": cat_b["id"]})
    assert len(cliente_b.get(f"{A}/reglas").json()["items"]) == 1
    assert len(cliente.get(f"{A}/reglas").json()["items"]) == 1
    assert tx(cliente, ta["id"])["categoria_id"] is None
    # ejecutar con IDs de A desde B no procesa nada
    r = cliente_b.post(f"{A}/clasificacion/ejecutar", json={"ids": [ta["id"]], "reclasificar": True})
    assert r.json()["procesados"] == 0
