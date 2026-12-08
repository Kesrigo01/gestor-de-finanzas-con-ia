"""Ayudas para probar la clasificación con `IAFalsa` (datos sintéticos)."""

import json

from pruebas.api.helpers import A


def categorias(c) -> dict[str, str]:
    r = c.get(f"{A}/categorias", params={"limite": 200})
    return {x["nombre"]: x["id"] for x in r.json()["items"]}


def crear_tx(c, cuenta, descripcion, importe="-10000.00", fecha="2026-11-10", **extra):
    r = c.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": fecha, "importe": importe, "descripcion": descripcion,
        **extra})
    assert r.status_code == 201, r.text
    return r.json()


def tx(c, tx_id):
    r = c.get(f"{A}/transacciones", params={"limite": 200})
    return next(t for t in r.json()["items"] if t["id"] == tx_id)


def clasificador(mapa: dict[str, tuple[str | None, str]], por_defecto=(None, "baja")):
    """Respuesta del proveedor falso: `mapa[texto] = (nombre de categoría | None, confianza)`.
    Lee las categorías y los ítems de lo que RECIBE el proveedor, como lo haría el modelo."""

    def responder(solicitud):
        entrada = json.loads(solicitud.usuario)
        por_nombre = {c["nombre"]: c["codigo"] for c in entrada["categorias"]}
        res = []
        for it in entrada["items"]:
            nombre, conf = mapa.get(it["texto"], por_defecto)
            res.append({"item": it["item"], "categoria": por_nombre.get(nombre) if nombre else None,
                        "confianza": conf})
        return json.dumps({"resultados": res})

    return responder


def consumo(c, mes=None):
    r = c.get(f"{A}/ia/consumo", params={"mes": mes} if mes else None)
    assert r.status_code == 200, r.text
    return r.json()


def aprobacion(c, ids, reclasificar=False) -> dict:
    """Lo que el usuario vería y aprobaría: textos y categorías de la previa. Si la previa no
    muestra nada porque la IA no está disponible, se deriva de los movimientos (sin palabras ocultas)."""
    from app.modulos.ia.saneador import sanear

    p = c.post(f"{A}/clasificacion/previa", json={"ids": ids, "reclasificar": reclasificar}).json()
    if p["ia_estado"] is None:
        return {"textos": [{"texto": i["texto"], "naturaleza": i["naturaleza"]} for i in p["items"]],
                "categorias": p["categorias"]}
    todas = c.get(f"{A}/transacciones", params={"limite": 200}).json()["items"]
    textos = [{"texto": sanear(t["descripcion"]), "naturaleza": t["tipo"]} for t in todas
              if t["id"] in ids and t["tipo"] in ("gasto", "ingreso") and sanear(t["descripcion"])]
    cats = c.get(f"{A}/clasificacion/categorias-envio").json()["categorias"]
    return {"textos": textos, "categorias": cats}


def aprobar_importacion(c, imp_id, excepto: tuple[int, ...] = ()) -> dict:
    """Cuerpo de confirmar con lo que la previa de importación mostró y el usuario aprobó."""
    filas = c.get(f"{A}/importaciones/{imp_id}/filas", params={"limite": 200}).json()["items"]
    textos = [{"texto": f["texto_ia"], "naturaleza": f["tipo"]} for f in filas
              if f["texto_ia"] and f["numero"] not in excepto]
    cats = c.get(f"{A}/clasificacion/categorias-envio").json()["categorias"]
    return {"textos_ia": textos, "categorias_ia": cats}
