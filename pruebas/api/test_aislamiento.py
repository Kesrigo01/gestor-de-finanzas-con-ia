"""Aislamiento entre dos usuarios de prueba: lo ajeno devuelve 404 y no aparece en listas."""

from uuid import uuid4

from pruebas.api.helpers import A, confirmar, crear_perfil, filas, previa, subir, transacciones
from pruebas.datos.csvs import BASE, csv_signo


def test_usuario_b_no_ve_ni_toca_lo_de_a(cliente, cliente_b, cuenta):
    a, b = cliente, cliente_b
    cat_a = a.get(f"{A}/categorias?limite=200").json()["items"][0]["id"]
    tx = a.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-02", "importe": "-10.00",
        "descripcion": "de A"}).json()
    perfil = crear_perfil(a)
    imp = previa(a, cuenta, perfil, csv_signo(BASE))
    a.put(f"{A}/presupuestos/{cat_a}/2026-03", json={"importe": "5.00"})
    # B tiene sus propias listas vacías (sin semilla de categorías ni datos)
    for ruta in ("cuentas", "transacciones", "perfiles-csv?solo_activos=false", "categorias",
                 "presupuestos?mes=2026-03"):
        assert b.get(f"{A}/{ruta}").json()["items"] == [], ruta
    assert transacciones(b) == []
    nf = str(uuid4())
    casos = [
        b.patch(f"{A}/cuentas/{cuenta['id']}", json={"nombre": "robada"}),
        b.patch(f"{A}/categorias/{cat_a}", json={"activa": False}),
        b.patch(f"{A}/transacciones/{tx['id']}", json={"descripcion": "robada"}),
        b.delete(f"{A}/transacciones/{tx['id']}"),
        b.put(f"{A}/perfiles-csv/{perfil['id']}", json={"configuracion": perfil["configuracion"]}),
        b.put(f"{A}/presupuestos/{cat_a}/2026-03", json={"importe": "9.00"}),
        b.get(f"{A}/importaciones/{imp['id']}"),
        b.get(f"{A}/importaciones/{imp['id']}/filas"),
        b.patch(f"{A}/importaciones/{imp['id']}/filas/1", json={"accion": "omitir"}),
        confirmar(b, imp["id"]),
        b.delete(f"{A}/importaciones/{imp['id']}"),
        # creación referenciando recursos de A
        b.post(f"{A}/transacciones", json={"cuenta_id": cuenta["id"], "fecha": "2026-03-01",
                                           "importe": "-1.00", "descripcion": "x"}),
        subir(b, cuenta, perfil, csv_signo(BASE)),
        b.patch(f"{A}/cuentas/{nf}", json={"activa": True}),
    ]
    assert [r.status_code for r in casos] == [404] * len(casos), [r.text for r in casos if r.status_code != 404]
    # Nada cambió para A
    assert a.get(f"{A}/cuentas").json()["items"][0]["nombre"] == "Principal"
    assert transacciones(a)[0]["descripcion"] == "de A"
    assert filas(a, imp["id"])[0]["accion"] == "importar"
    assert a.get(f"{A}/presupuestos?mes=2026-03").json()["items"][0]["importe"] == "5.00"


def test_misma_importacion_en_ambos_usuarios_no_interfiere(cliente, cliente_b, cuenta):
    contenido = csv_signo(BASE)
    cuenta_b = cliente_b.post(f"{A}/cuentas", json={"nombre": "Principal", "tipo": "ahorros"}).json()
    for c, cu in ((cliente, cuenta), (cliente_b, cuenta_b)):
        p = crear_perfil(c)
        assert confirmar(c, previa(c, cu, p, contenido)["id"]).status_code == 200
    assert len(transacciones(cliente)) == 3 and len(transacciones(cliente_b)) == 3
    assert {t["id"] for t in transacciones(cliente)}.isdisjoint(t["id"] for t in transacciones(cliente_b))
