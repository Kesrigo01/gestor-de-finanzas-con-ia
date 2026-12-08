"""Salud, seguridad (Host, Origin, cabeceras, límites), cuentas, categorías, movimientos, presupuestos."""

from decimal import Decimal

import pytest

A = "/api/v1"


def test_salud(cliente):
    r = cliente.get(f"{A}/salud")
    assert r.status_code == 200 and r.json() == {"estado": "ok", "base_datos": "ok"}


# ------------------------------------------------------------- seguridad


def test_host_no_permitido(cliente):
    r = cliente.get(f"{A}/salud", headers={"Host": "evil.example"})
    assert r.status_code == 400
    assert cliente.get(f"{A}/salud", headers={"Host": "127.0.0.1:8000"}).status_code == 200


@pytest.mark.parametrize("origen", ["http://evil.example", "http://localhost:8001",
                                    "http://localhost:8000/", "https://localhost:8000", None])
def test_escritura_con_origin_incorrecto(cliente, origen):
    if origen is None:  # el cliente de prueba trae Origin por defecto: se elimina
        cliente.headers.pop("Origin")
        cab = {}
    else:
        cab = {"Origin": origen}
    r = cliente.post(f"{A}/cuentas", json={"nombre": "X", "tipo": "otra"}, headers=cab)
    assert r.status_code == 403 and r.json()["codigo"] == "origen_no_permitido"
    assert cliente.get(f"{A}/cuentas").json()["items"] == []


def test_escritura_sin_x_app_request(cliente):
    cliente.headers.pop("X-App-Request")
    r = cliente.post(f"{A}/cuentas", json={"nombre": "X", "tipo": "otra"})
    assert r.status_code == 403 and r.json()["codigo"] == "cabecera_requerida"
    cliente.headers["X-App-Request"] = "0"
    assert cliente.patch(f"{A}/cuentas/x", json={}).status_code == 403


def test_lecturas_no_exigen_origin(cliente):
    cliente.headers.pop("Origin")
    cliente.headers.pop("X-App-Request")
    assert cliente.get(f"{A}/cuentas").status_code == 200


def test_cabeceras_de_seguridad_y_sin_cors(cliente):
    r = cliente.get(f"{A}/salud", headers={"Origin": "http://evil.example"})
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"
    assert "access-control-allow-origin" not in r.headers
    pre = cliente.options(f"{A}/cuentas", headers={
        "Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers


def test_openapi_solo_en_desarrollo(cliente, limpia):
    from pruebas.conftest import hacer_cliente

    assert cliente.get("/openapi.json").status_code == 404
    assert cliente.get("/docs").status_code == 404
    dev = hacer_cliente(limpia, entorno="desarrollo")
    assert dev.get("/openapi.json").status_code == 200
    dev.__exit__(None, None, None)


def test_limite_de_cuerpo(cliente):
    r = cliente.post(f"{A}/cuentas", content=b"x" * (1024 * 1024 + 1),
                     headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["codigo"] == "cuerpo_demasiado_grande"


def test_errores_problem_json_sin_datos(cliente):
    r = cliente.post(f"{A}/transacciones", json={"importe": 12.5, "descripcion": "SECRETO-XYZ"})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["codigo"] == "validacion"
    assert "SECRETO-XYZ" not in r.text and "12.5" not in r.text
    assert cliente.get(f"{A}/ruta-inexistente").json()["codigo"] == "no_encontrado"


# ------------------------------------------------------- cuentas y categorías


def test_cuentas_crud_y_paginacion(cliente):
    for n in ("B", "A", "C"):
        assert cliente.post(f"{A}/cuentas", json={"nombre": n, "tipo": "corriente"}).status_code == 201
    assert cliente.post(f"{A}/cuentas", json={"nombre": "A", "tipo": "otra"}).json()["codigo"] == "nombre_duplicado"
    assert cliente.post(f"{A}/cuentas", json={"nombre": "Z", "tipo": "otra", "moneda": "USD"}).status_code == 422
    p1 = cliente.get(f"{A}/cuentas?limite=2").json()
    assert [i["nombre"] for i in p1["items"]] == ["A", "B"] and p1["siguiente"]
    p2 = cliente.get(f"{A}/cuentas?limite=2&cursor={p1['siguiente']}").json()
    assert [i["nombre"] for i in p2["items"]] == ["C"] and p2["siguiente"] is None
    assert cliente.get(f"{A}/cuentas?limite=201").status_code == 422
    assert cliente.get(f"{A}/cuentas?cursor=basura").status_code == 422
    cid = p1["items"][0]["id"]
    r = cliente.patch(f"{A}/cuentas/{cid}", json={"activa": False, "nombre": "A2"})
    assert r.json()["activa"] is False and r.json()["nombre"] == "A2"
    assert cliente.patch(f"{A}/cuentas/{cid}", json={"moneda": "USD"}).status_code == 422


def test_categorias_con_semilla(cliente):
    items = cliente.get(f"{A}/categorias?limite=200").json()["items"]
    assert len(items) == 12 and {i["naturaleza"] for i in items} == {"gasto", "ingreso"}
    r = cliente.post(f"{A}/categorias", json={"nombre": "Mascotas", "naturaleza": "gasto"})
    assert r.status_code == 201
    assert cliente.post(f"{A}/categorias", json={"nombre": "Mascotas", "naturaleza": "gasto"}).status_code == 409
    assert cliente.post(f"{A}/categorias", json={"nombre": "Mascotas", "naturaleza": "ingreso"}).status_code == 201
    r2 = cliente.patch(f"{A}/categorias/{r.json()['id']}", json={"activa": False})
    assert r2.json()["activa"] is False


# ------------------------------------------------------------- movimientos


def cat(cliente, nombre):
    items = cliente.get(f"{A}/categorias?limite=200").json()["items"]
    return next(i["id"] for i in items if i["nombre"] == nombre)


def test_alta_manual_dinero_como_cadena(cliente, cuenta):
    r = cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-05", "importe": "-45000", "descripcion": " Mercado "})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["importe"] == "-45000.00" and j["tipo"] == "gasto" and j["origen"] == "manual"
    assert j["origen_categoria"] == "ninguno" and j["descripcion"] == "Mercado"
    assert '"importe":"-45000.00"' in r.text.replace(" ", "")
    for malo in (-45000.5, 45000, "1.005", "abc"):
        r = cliente.post(f"{A}/transacciones", json={
            "cuenta_id": cuenta["id"], "fecha": "2026-03-05", "importe": malo, "descripcion": "x"})
        assert r.status_code == 422, malo
    r = cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-05", "importe": "0.00", "descripcion": "x"})
    assert r.json()["codigo"] == "importe_cero"


def test_categoria_en_alta_y_validaciones(cliente, cuenta):
    base = {"cuenta_id": cuenta["id"], "fecha": "2026-03-05", "importe": "-10.00", "descripcion": "x"}
    ok = cliente.post(f"{A}/transacciones", json={**base, "categoria_id": cat(cliente, "Transporte")})
    assert ok.json()["origen_categoria"] == "manual" and Decimal(ok.json()["confianza"]) == 1
    mal = cliente.post(f"{A}/transacciones", json={**base, "categoria_id": cat(cliente, "Salario")})
    assert mal.json()["codigo"] == "categoria_no_aplica"
    tr = cliente.post(f"{A}/transacciones", json={**base, "tipo": "transferencia",
                                                  "categoria_id": cat(cliente, "Transporte")})
    assert tr.status_code == 422
    sin_cuenta = cliente.post(f"{A}/transacciones", json={**base, "cuenta_id": "00000000-0000-4000-8000-0000000000aa"})
    assert sin_cuenta.status_code == 404


def test_filtros_edicion_categoria_manual_y_anulacion(cliente, cuenta):
    def alta(f, imp, d, **kw):
        return cliente.post(f"{A}/transacciones", json={
            "cuenta_id": cuenta["id"], "fecha": f, "importe": imp, "descripcion": d, **kw}).json()

    t1 = alta("2026-03-01", "-10.00", "Cafe 100%_")
    t2 = alta("2026-03-02", "500.00", "Nomina")
    t3 = alta("2026-03-03", "-20.00", "Taxi", categoria_id=cat(cliente, "Transporte"))
    q = lambda s: [x["id"] for x in cliente.get(f"{A}/transacciones?{s}").json()["items"]]  # noqa: E731
    assert q("") == [t3["id"], t2["id"], t1["id"]]  # fecha descendente
    assert q("desde=2026-03-02&hasta=2026-03-02") == [t2["id"]]
    assert q("tipo=ingreso") == [t2["id"]]
    assert q("sin_categoria=true") == [t2["id"], t1["id"]]
    assert q(f"categoria_id={cat(cliente, 'Transporte')}") == [t3["id"]]
    assert q(f"cuenta_id={cuenta['id']}&texto=100%25_") == [t1["id"]]
    assert q("texto=%25") == [t1["id"]]  # el comodín se escapa
    p = cliente.get(f"{A}/transacciones?limite=2").json()
    assert len(p["items"]) == 2 and p["siguiente"]
    assert q(f"cursor={p['siguiente']}") == [t1["id"]]

    # Cambiar categoría: origen manual, confianza 1 (la regla `recordar` es de t4)
    r = cliente.patch(f"{A}/transacciones/{t1['id']}",
                      json={"categoria_id": cat(cliente, "Alimentación"), "recordar": False})
    assert r.json()["origen_categoria"] == "manual" and Decimal(r.json()["confianza"]) == 1
    r = cliente.patch(f"{A}/transacciones/{t1['id']}", json={"categoria_id": None})
    assert r.json()["categoria_id"] is None and r.json()["origen_categoria"] == "ninguno"
    r = cliente.patch(f"{A}/transacciones/{t1['id']}", json={"importe": "-11.50", "tipo": "transferencia"})
    assert r.json()["importe"] == "-11.50" and r.json()["tipo"] == "transferencia"

    assert cliente.delete(f"{A}/transacciones/{t1['id']}").status_code == 204
    assert cliente.delete(f"{A}/transacciones/{t1['id']}").status_code == 204
    assert t1["id"] not in q("")
    assert t1["id"] in q("incluir_anuladas=true")
    assert cliente.patch(f"{A}/transacciones/{t1['id']}", json={"importe": "-1"}).json()["codigo"] == "transaccion_anulada"


def test_presupuestos(cliente):
    g, i = cat(cliente, "Vivienda"), cat(cliente, "Salario")
    r = cliente.put(f"{A}/presupuestos/{g}/2026-03", json={"importe": "1500000.00"})
    assert r.status_code == 200 and r.json() == {"categoria_id": g, "mes": "2026-03", "importe": "1500000.00"}
    r = cliente.put(f"{A}/presupuestos/{g}/2026-03", json={"importe": "1800000.50"})
    assert r.json()["importe"] == "1800000.50"
    items = cliente.get(f"{A}/presupuestos?mes=2026-03").json()["items"]
    assert len(items) == 1 and items[0]["importe"] == "1800000.50"
    assert cliente.get(f"{A}/presupuestos?mes=2026-04").json()["items"] == []
    assert cliente.put(f"{A}/presupuestos/{i}/2026-03", json={"importe": "1.00"}).json()["codigo"] == "categoria_no_aplica"
    assert cliente.put(f"{A}/presupuestos/{g}/2026-03", json={"importe": "-1.00"}).status_code == 422
    assert cliente.put(f"{A}/presupuestos/{g}/2026-3x", json={"importe": "1.00"}).json()["codigo"] == "mes_invalido"
    assert cliente.get(f"{A}/presupuestos?mes=nope").status_code == 422


def test_textos_se_recortan_antes_de_validar(cliente, cuenta):
    base = {"cuenta_id": cuenta["id"], "fecha": "2026-03-05", "importe": "-1.00"}
    assert cliente.post(f"{A}/transacciones", json={**base, "descripcion": "   "}).status_code == 422
    ok = cliente.post(f"{A}/transacciones", json={**base, "descripcion": "  Cafe  "})
    assert ok.json()["descripcion"] == "Cafe"
    assert cliente.patch(f"{A}/transacciones/{ok.json()['id']}",
                         json={"descripcion": " \t "}).status_code == 422
    assert cliente.post(f"{A}/cuentas", json={"nombre": "  ", "tipo": "otra"}).status_code == 422
    c2 = cliente.post(f"{A}/cuentas", json={"nombre": "  Ahorro  ", "tipo": "otra"}).json()
    assert c2["nombre"] == "Ahorro"
    assert cliente.patch(f"{A}/cuentas/{c2['id']}", json={"nombre": " "}).status_code == 422
    assert cliente.patch(f"{A}/cuentas/{c2['id']}", json={"nombre": " Otro "}).json()["nombre"] == "Otro"
    assert cliente.post(f"{A}/categorias", json={"nombre": " ", "naturaleza": "gasto"}).status_code == 422
    cat = cliente.post(f"{A}/categorias", json={"nombre": " Mascotas ", "naturaleza": "gasto"}).json()
    assert cat["nombre"] == "Mascotas"
    assert cliente.patch(f"{A}/categorias/{cat['id']}", json={"nombre": "  "}).status_code == 422
    # la unicidad sigue distinguiendo mayúsculas
    assert cliente.post(f"{A}/cuentas", json={"nombre": "ahorro", "tipo": "otra"}).status_code == 201
    assert cliente.post(f"{A}/cuentas", json={"nombre": " Otro ", "tipo": "otra"}).json()["codigo"] == "nombre_duplicado"
