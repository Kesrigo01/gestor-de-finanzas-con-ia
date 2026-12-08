"""Perfiles CSV e importación completa (arquitectura §5)."""

import logging

import pytest
from sqlalchemy import text

from pruebas.api.helpers import A, confirmar, crear_perfil, filas, previa, subir, transacciones
from pruebas.datos.csvs import BASE, PERFIL_SIGNO, csv_signo, perfil


def test_inspeccionar_no_guarda(cliente):
    contenido = csv_signo(BASE * 5)
    r = cliente.post(f"{A}/perfiles-csv/inspeccionar", data={"delimitador": ";"},
                     files={"archivo": ("x.csv", contenido, "text/csv")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["columnas"] == ["Fecha", "Detalle", "Valor", "Ref"] and len(j["filas"]) == 10
    assert j["sugerido"] == {"codificacion": "utf-8-sig", "delimitador": ";"}
    assert cliente.get(f"{A}/perfiles-csv").json()["items"] == []
    mal = cliente.post(f"{A}/perfiles-csv/inspeccionar", data={"codificacion": "utf-16"},
                       files={"archivo": ("x.csv", contenido, "text/csv")})
    assert mal.status_code == 422


def test_perfiles_versionados(cliente, cuenta):
    p1 = crear_perfil(cliente)
    assert p1["version"] == 1 and p1["configuracion"]["referencia_unica"] is False
    dup = cliente.post(f"{A}/perfiles-csv", json={"nombre": "Banco X", "configuracion": PERFIL_SIGNO})
    assert dup.status_code == 409
    invalido = cliente.post(f"{A}/perfiles-csv", json={
        "nombre": "Malo", "configuracion": perfil(formato_fecha="%d/%m")})
    assert invalido.status_code == 422
    sin_modo = cliente.post(f"{A}/perfiles-csv", json={
        "nombre": "Malo", "configuracion": {**PERFIL_SIGNO, "extra": 1}})
    assert sin_modo.status_code == 422

    p2 = cliente.put(f"{A}/perfiles-csv/{p1['id']}",
                     json={"configuracion": perfil(separador_decimal=".", separador_miles=",")}).json()
    assert p2["version"] == 2 and p2["nombre"] == "Banco X" and p2["activo"] is True
    assert p2["id"] != p1["id"]
    assert [p["version"] for p in cliente.get(f"{A}/perfiles-csv").json()["items"]] == [2]
    todos = cliente.get(f"{A}/perfiles-csv?solo_activos=false").json()["items"]
    assert sorted(p["version"] for p in todos) == [1, 2]
    # la versión 1 es inmutable y ya no se edita ni se usa para importar
    assert cliente.put(f"{A}/perfiles-csv/{p1['id']}", json={"configuracion": PERFIL_SIGNO}).status_code == 409
    r = subir(cliente, cuenta, p1, csv_signo(BASE))
    assert r.status_code == 409 and r.json()["codigo"] == "perfil_inactivo"
    # el contenido de la v1 sigue igual
    v1 = next(p for p in todos if p["version"] == 1)
    assert v1["configuracion"]["separador_decimal"] == ","


def test_importacion_completa_y_reimportacion(cliente, cuenta, motor_prop):
    p = crear_perfil(cliente)
    contenido = csv_signo(BASE + [("04/03/2026", "Pago tarjeta visa", "-500,00", "")])
    imp = previa(cliente, cuenta, p, contenido)
    assert (imp["estado"], imp["total"], imp["nuevas"], imp["duplicadas"], imp["errores"]) == \
        ("previa", 4, 4, 0, 0)
    assert imp["posibles_duplicadas"] == 0
    assert transacciones(cliente) == []  # la previa no crea movimientos
    fs = filas(cliente, imp["id"])
    assert [f["estado"] for f in fs] == ["nueva"] * 4 and fs[0]["importe"] == "-45000.00"
    assert fs[3]["tipo"] == "transferencia" and fs[1]["tipo"] == "ingreso"
    assert "huella" not in fs[0]

    r = confirmar(cliente, imp["id"])
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["estado"] == "confirmada" and res["nuevas"] == 4 and res["confirmada_en"]
    txs = transacciones(cliente)
    assert len(txs) == 4 and {t["origen"] for t in txs} == {"csv"}
    assert all(t["importacion_id"] == imp["id"] for t in txs)
    assert sorted(t["importe"] for t in txs) == sorted(["-45000.00", "3000000.00", "-8500.50", "-500.00"])
    with motor_prop.connect() as c:  # las filas temporales se borran al confirmar
        assert c.execute(text("SELECT count(*) FROM importacion_filas")).scalar() == 0

    # Repetir confirmar devuelve el mismo resultado y no duplica
    r2 = confirmar(cliente, imp["id"])
    assert r2.status_code == 200 and r2.json() == res
    assert len(transacciones(cliente)) == 4
    # Reimportar el mismo archivo: 409
    r3 = subir(cliente, cuenta, p, contenido)
    assert r3.status_code == 409 and r3.json()["codigo"] == "archivo_duplicado"
    # Archivo solapado (otro hash): 3 duplicadas por huella, 1 nueva
    solapado = csv_signo(BASE + [("05/03/2026", "COMPRA NUEVA", "-1.000,00", "")])
    imp2 = previa(cliente, cuenta, p, solapado)
    assert (imp2["nuevas"], imp2["duplicadas"]) == (1, 3)
    assert [f["estado"] for f in filas(cliente, imp2["id"])] == ["duplicada"] * 3 + ["nueva"]
    assert confirmar(cliente, imp2["id"]).json()["nuevas"] == 1
    assert len(transacciones(cliente)) == 5


def test_dos_compras_iguales_se_conservan(cliente, cuenta, motor_prop):
    p = crear_perfil(cliente)
    igual = ("01/03/2026", "COMPRA CAFE", "-5.000,00", "")
    imp = previa(cliente, cuenta, p, csv_signo([igual, igual, ("02/03/2026", "OTRA", "-1,00", "")]))
    assert imp["nuevas"] == 3 and imp["duplicadas"] == 0
    confirmar(cliente, imp["id"])
    with motor_prop.connect() as c:
        oc = [r[0] for r in c.execute(text(
            "SELECT ocurrencia FROM transacciones WHERE descripcion='COMPRA CAFE' ORDER BY ocurrencia"))]
    assert oc == [1, 2]
    # un archivo solapado con ambas compras no las duplica
    imp2 = previa(cliente, cuenta, p, csv_signo([igual, igual, ("03/03/2026", "NUEVA", "-2,00", "")]))
    assert (imp2["nuevas"], imp2["duplicadas"]) == (1, 2)
    confirmar(cliente, imp2["id"])
    assert len(transacciones(cliente)) == 4


def test_exportaciones_parciales_y_forzar_importar(cliente, cuenta, motor_prop):
    p = crear_perfil(cliente)
    x = ("01/03/2026", "COMPRA CAFE", "-5.000,00", "")
    confirmar(cliente, previa(cliente, cuenta, p, csv_signo([x]))["id"])
    imp = previa(cliente, cuenta, p, csv_signo([x, ("02/03/2026", "Z", "-3,00", "")]))
    assert filas(cliente, imp["id"])[0]["estado"] == "duplicada"
    r = cliente.patch(f"{A}/importaciones/{imp['id']}/filas/1", json={"accion": "importar", "enviar_ia": False})
    assert r.status_code == 200 and r.json()["accion"] == "importar" and r.json()["enviar_ia"] is False
    assert confirmar(cliente, imp["id"]).status_code == 200
    with motor_prop.connect() as c:
        oc = [r[0] for r in c.execute(text(
            "SELECT ocurrencia FROM transacciones WHERE descripcion='COMPRA CAFE' ORDER BY ocurrencia"))]
    assert oc == [1, 2]


def test_posible_duplicado_decidir_vincular(cliente, cuenta, motor_prop):
    p = crear_perfil(cliente)
    manual = cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-02", "importe": "-45000.00",
        "descripcion": "Supermercado (manual)"}).json()
    lejos = cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-20", "importe": "-8500.50", "descripcion": "lejano"})
    assert lejos.status_code == 201
    imp = previa(cliente, cuenta, p, csv_signo(BASE))
    assert imp["posibles_duplicadas"] == 1
    fs = filas(cliente, imp["id"])
    assert [f["estado"] for f in fs] == ["posible_duplicada", "nueva", "nueva"]  # fuera de ±3 días: nueva
    assert fs[0]["accion"] is None and fs[0]["transaccion_candidata_id"] == manual["id"]
    r = confirmar(cliente, imp["id"])
    assert r.status_code == 409 and r.json()["codigo"] == "decision_pendiente"
    assert transacciones(cliente, incluir_anuladas="true").__len__() == 2  # nada se importó

    assert cliente.patch(f"{A}/importaciones/{imp['id']}/filas/2", json={"accion": "vincular"}).status_code == 422
    assert cliente.patch(f"{A}/importaciones/{imp['id']}/filas/1", json={"accion": "vincular"}).status_code == 200
    r = confirmar(cliente, imp["id"])
    assert r.status_code == 200 and r.json()["nuevas"] == 2
    txs = transacciones(cliente)
    assert len(txs) == 4  # 2 manuales + 2 nuevas; el vinculado no se duplica
    vinc = next(t for t in txs if t["id"] == manual["id"])
    assert vinc["descripcion"] == "Supermercado (manual)" and vinc["origen"] == "manual"
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT huella IS NOT NULL AND ocurrencia = 1 FROM transacciones WHERE id=:i"),
                         {"i": manual["id"]}).scalar() is True
    # Reimportar la misma fila en otro archivo: ahora es duplicada por huella
    imp2 = previa(cliente, cuenta, p, csv_signo(BASE[:1] + [("09/03/2026", "EXTRA", "-1,00", "")]))
    assert filas(cliente, imp2["id"])[0]["estado"] == "duplicada"


@pytest.mark.parametrize("accion,importadas", [("omitir", 2), ("importar", 3)])
def test_posible_duplicado_omitir_o_importar(cliente, cuenta, accion, importadas):
    p = crear_perfil(cliente)
    cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-04", "importe": "-45000.00", "descripcion": "manual"})
    imp = previa(cliente, cuenta, p, csv_signo(BASE))
    cliente.patch(f"{A}/importaciones/{imp['id']}/filas/1", json={"accion": accion})
    res = confirmar(cliente, imp["id"]).json()
    assert res["nuevas"] == importadas and res["duplicadas"] == 3 - importadas
    assert len([t for t in transacciones(cliente) if t["origen"] == "csv"]) == importadas
    assert len([t for t in transacciones(cliente) if t["origen"] == "manual"]) == 1


def test_csv_de_otro_perfil_es_posible_duplicado(cliente, cuenta):
    p1 = crear_perfil(cliente)
    confirmar(cliente, previa(cliente, cuenta, p1, csv_signo([("01/03/2026", "COMPRA A", "-10,00", "")]))["id"])
    # mismo perfil, fecha cercana, distinto texto: no se marca
    mismo = previa(cliente, cuenta, p1, csv_signo([("02/03/2026", "OTRA COSA", "-10,00", "")]))
    assert filas(cliente, mismo["id"])[0]["estado"] == "nueva"
    # otro perfil: sí
    p2 = crear_perfil(cliente, nombre="Otro banco")
    otro = previa(cliente, cuenta, p2, csv_signo([("02/03/2026", "OTRO TEXTO", "-10,00", "")]))
    f = filas(cliente, otro["id"])[0]
    assert f["estado"] == "posible_duplicada"
    assert cliente.patch(f"{A}/importaciones/{otro['id']}/filas/1", json={"accion": "vincular"}).status_code == 422


def test_filas_con_error_exigen_aceptacion(cliente, cuenta):
    p = crear_perfil(cliente)
    contenido = csv_signo(BASE[:1] + [("31/02/2026", "MALA", "1,00", ""), ("01/03/2026", "X", "abc", "")])
    imp = previa(cliente, cuenta, p, contenido)
    assert (imp["total"], imp["nuevas"], imp["errores"]) == (3, 1, 2)
    fs = filas(cliente, imp["id"], estado="error")
    assert [f["error_codigo"] for f in fs] == ["fecha_invalida", "importe_invalido"]
    assert fs[0]["importe"] is None and fs[0]["accion"] == "omitir"
    assert cliente.patch(f"{A}/importaciones/{imp['id']}/filas/2", json={"accion": "importar"}).status_code == 422
    r = confirmar(cliente, imp["id"])
    assert r.status_code == 409 and r.json()["codigo"] == "errores_sin_aceptar"
    r = confirmar(cliente, imp["id"], aceptar_errores=True)
    assert r.status_code == 200 and r.json()["errores"] == 2 and r.json()["nuevas"] == 1
    assert len(transacciones(cliente)) == 1


def test_corregir_tipo_en_la_previa(cliente, cuenta):
    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo(BASE[:1]))
    cliente.patch(f"{A}/importaciones/{imp['id']}/filas/1", json={"tipo": "transferencia"})
    confirmar(cliente, imp["id"])
    assert transacciones(cliente)[0]["tipo"] == "transferencia"


def test_descartar_y_estados_finales(cliente, cuenta):
    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo(BASE))
    r = cliente.delete(f"{A}/importaciones/{imp['id']}")
    assert r.status_code == 200 and r.json()["estado"] == "descartada"
    assert filas(cliente, imp["id"]) == []
    assert confirmar(cliente, imp["id"]).json()["codigo"] == "importacion_descartada"
    assert cliente.patch(f"{A}/importaciones/{imp['id']}/filas/1", json={"accion": "omitir"}).status_code == 409
    assert transacciones(cliente) == []
    # tras descartar, el mismo archivo puede cargarse de nuevo y confirmarse; entonces no se descarta
    ok = previa(cliente, cuenta, p, csv_signo(BASE))
    confirmar(cliente, ok["id"])
    assert cliente.delete(f"{A}/importaciones/{ok['id']}").status_code == 409


def test_expiracion(cliente, cuenta, motor_prop, limpia):
    from pruebas.conftest import hacer_cliente

    p = crear_perfil(cliente)
    vieja = previa(cliente, cuenta, p, csv_signo(BASE))

    def vencer(imp_id):
        with motor_prop.begin() as c:
            c.execute(text("UPDATE importaciones SET expira_en = now() - interval '1 minute' WHERE id=:i"),
                      {"i": imp_id})

    vencer(vieja["id"])
    r = confirmar(cliente, vieja["id"])
    assert r.status_code == 410 and r.json()["codigo"] == "importacion_vencida"
    assert transacciones(cliente) == []
    # crear otra previa purga las vencidas
    previa(cliente, cuenta, p, csv_signo(BASE[:1]))
    assert cliente.get(f"{A}/importaciones/{vieja['id']}").json()["estado"] == "descartada"
    assert filas(cliente, vieja["id"]) == []
    # purga al arrancar
    otra = previa(cliente, cuenta, p, csv_signo(BASE[1:2]))
    vencer(otra["id"])
    arranque = hacer_cliente(limpia)  # el ciclo de vida purga al arrancar
    assert arranque.get(f"{A}/importaciones/{otra['id']}").json()["estado"] == "descartada"
    arranque.__exit__(None, None, None)


def test_limites_de_carga(cliente, cuenta):
    p = crear_perfil(cliente)
    grande = b"Fecha;Detalle;Valor;Ref\n" + b"x" * (5 * 1024 * 1024 + 70 * 1024)
    r = subir(cliente, cuenta, p, grande)
    assert r.status_code == 413
    justo_encima = b"x" * (5 * 1024 * 1024 + 1)
    assert subir(cliente, cuenta, p, justo_encima).json()["codigo"] == "archivo_demasiado_grande"
    muchas = csv_signo([("01/03/2026", f"C{i}", "-1,00", "") for i in range(10_001)])
    r = subir(cliente, cuenta, p, muchas)
    assert r.status_code == 422 and r.json()["codigo"] == "demasiadas_filas"
    exacto = csv_signo([("01/03/2026", f"C{i}", "-1,00", "") for i in range(10_000)])
    assert subir(cliente, cuenta, p, exacto).status_code == 201
    larga = csv_signo([("01/03/2026", "D" * 301, "-1,00", "")])
    imp = previa(cliente, cuenta, p, larga)
    assert imp["errores"] == 1 and filas(cliente, imp["id"])[0]["error_codigo"] == "descripcion_larga"
    assert subir(cliente, cuenta, p, b"").json()["codigo"] == "archivo_vacio"


def test_referencia_unica(cliente, cuenta):
    cfg = perfil(referencia_unica=True)
    p = crear_perfil(cliente, cfg)
    f = [("01/03/2026", "COMPRA A", "-10,00", "R1"), ("05/03/2026", "OTRO TEXTO", "-99,00", "R1"),
         ("02/03/2026", "COMPRA B", "-20,00", "R2")]
    imp = previa(cliente, cuenta, p, csv_signo(f))
    assert [x["estado"] for x in filas(cliente, imp["id"])] == ["nueva", "duplicada", "nueva"]
    confirmar(cliente, imp["id"])
    # misma referencia en otro archivo, con fecha/importe distintos: duplicada por referencia
    imp2 = previa(cliente, cuenta, p, csv_signo([("09/04/2026", "CAMBIADO", "-11,00", "R1")]))
    assert filas(cliente, imp2["id"])[0]["estado"] == "duplicada"


def test_logs_sin_datos_financieros(cliente, cuenta, caplog):
    caplog.set_level(logging.DEBUG)
    p = crear_perfil(cliente)
    secreto = "DESCRIPCION-SECRETA-777"
    imp = previa(cliente, cuenta, p, csv_signo([("01/03/2026", secreto, "-123.456,78", "REF-SECRETA")]))
    confirmar(cliente, imp["id"])
    cliente.get(f"{A}/transacciones", params={"texto": secreto})
    cliente.post(f"{A}/transacciones", json={"cuenta_id": cuenta["id"], "fecha": "2026-03-05",
                                             "importe": "999999.99", "descripcion": secreto})
    todo = "\n".join(
        f"{r.name} {r.getMessage()}" for r in caplog.records if not r.name.startswith(("httpx", "httpcore"))
    )  # httpx es el cliente de la prueba, no la aplicación
    for prohibido in (secreto, "123456", "123.456", "REF-SECRETA", "999999"):
        assert prohibido not in todo
    assert "GET /api/v1/transacciones" in todo  # sí se registra método y ruta, sin query


def test_confirmar_valida_cuerpo_opcional(cliente, cuenta):
    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo(BASE[:1] + [("31/02/2026", "MALA", "1,00", "")]))
    url = f"{A}/importaciones/{imp['id']}/confirmar"
    assert cliente.post(url, json={"aceptar_errores": "quizas"}).status_code == 422
    assert cliente.post(url, json={"otro": True}).status_code == 422
    assert cliente.post(url, json=[1]).status_code == 422
    sin_cuerpo = cliente.post(url)  # sin cuerpo = aceptar_errores false
    assert sin_cuerpo.status_code == 409 and sin_cuerpo.json()["codigo"] == "errores_sin_aceptar"
    assert cliente.post(url, json={"aceptar_errores": True}).status_code == 200


def test_vencida_siempre_410_y_descartada_vigente_409(cliente, cuenta, motor_prop):
    p = crear_perfil(cliente)

    def vencer(imp_id):
        with motor_prop.begin() as c:
            c.execute(text("UPDATE importaciones SET expira_en = now() - interval '1 minute' "
                           "WHERE id=:i"), {"i": imp_id})

    # vencida sin purgar
    a = previa(cliente, cuenta, p, csv_signo(BASE[:1]))
    vencer(a["id"])
    assert confirmar(cliente, a["id"]).status_code == 410
    # vencida y ya purgada (descartada por vencimiento): sigue siendo 410
    previa(cliente, cuenta, p, csv_signo(BASE[1:2]))  # crear otra purga las vencidas
    assert cliente.get(f"{A}/importaciones/{a['id']}").json()["estado"] == "descartada"
    r = confirmar(cliente, a["id"])
    assert r.status_code == 410 and r.json()["codigo"] == "importacion_vencida"
    assert cliente.patch(f"{A}/importaciones/{a['id']}/filas/1",
                         json={"accion": "omitir"}).status_code == 410
    # descartada por el usuario, aún vigente: 409
    b = previa(cliente, cuenta, p, csv_signo(BASE[2:3]))
    cliente.delete(f"{A}/importaciones/{b['id']}")
    assert confirmar(cliente, b["id"]).status_code == 409
    # una descartada por el usuario, ya pasado expira_en, no se distingue de una vencida: 410
    vencer(b["id"])
    assert confirmar(cliente, b["id"]).status_code == 410


def test_dos_filas_no_se_vinculan_al_mismo_candidato(cliente, cuenta):
    p = crear_perfil(cliente)
    cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-02", "importe": "-10,00".replace(",", "."),
        "descripcion": "manual"})
    imp = previa(cliente, cuenta, p, csv_signo([("01/03/2026", "UNO", "-10,00", ""),
                                                ("03/03/2026", "DOS", "-10,00", "")]))
    fs = filas(cliente, imp["id"])
    assert [f["estado"] for f in fs] == ["posible_duplicada"] * 2
    assert fs[0]["transaccion_candidata_id"] == fs[1]["transaccion_candidata_id"]
    url = f"{A}/importaciones/{imp['id']}/filas"
    assert cliente.patch(f"{url}/1", json={"accion": "vincular"}).status_code == 200
    r = cliente.patch(f"{url}/2", json={"accion": "vincular"})
    assert r.status_code == 422 and r.json()["codigo"] == "candidato_ya_vinculado"
    assert cliente.patch(f"{url}/2", json={"accion": "importar"}).status_code == 200
    assert confirmar(cliente, imp["id"]).status_code == 200


def test_consultas_de_la_previa_no_crecen_con_las_filas(cliente, cuenta):
    from sqlalchemy import event

    p = crear_perfil(cliente)
    for i in range(5):  # candidatos reales para que la detección trabaje
        cliente.post(f"{A}/transacciones", json={
            "cuenta_id": cuenta["id"], "fecha": f"2026-03-{i + 1:02d}", "importe": f"-{i + 1}.00",
            "descripcion": f"manual {i}"})
    motor = cliente.app.state.fabrica.kw["bind"]
    cuenta_sql = []
    event.listen(motor, "before_cursor_execute", lambda *a: cuenta_sql.append(1))

    def consultas(n):
        cuenta_sql.clear()
        filas_csv = [(f"{(i % 28) + 1:02d}/03/2026", f"COMPRA {n} {i}", f"-{(i % 9) + 1},00", "")
                     for i in range(n)]
        imp = previa(cliente, cuenta, p, csv_signo(filas_csv))
        assert imp["posibles_duplicadas"] > 0
        return len(cuenta_sql)

    assert consultas(20) == consultas(400)


def test_perfil_con_nombre_recortado(cliente):
    r = cliente.post(f"{A}/perfiles-csv", json={"nombre": "  Banco  ", "configuracion": PERFIL_SIGNO})
    assert r.status_code == 201 and r.json()["nombre"] == "Banco"
    assert cliente.post(f"{A}/perfiles-csv", json={"nombre": "   ", "configuracion": PERFIL_SIGNO}).status_code == 422


def test_confirmar_con_cuenta_inactiva(cliente, cuenta, motor_prop):
    p = crear_perfil(cliente)
    ya = previa(cliente, cuenta, p, csv_signo(BASE[:1]))
    pendiente = previa(cliente, cuenta, p, csv_signo(BASE[1:]))
    assert confirmar(cliente, ya["id"]).status_code == 200
    cliente.patch(f"{A}/cuentas/{cuenta['id']}", json={"activa": False})
    # ya confirmada: idempotente aunque la cuenta se desactive después
    assert confirmar(cliente, ya["id"]).status_code == 200
    # pendiente: 422, sin guardar nada y la previa sigue intacta
    r = confirmar(cliente, pendiente["id"])
    assert r.status_code == 422 and r.json()["codigo"] == "cuenta_inactiva"
    assert len(transacciones(cliente)) == 1
    assert cliente.get(f"{A}/importaciones/{pendiente['id']}").json()["estado"] == "previa"
    assert len(filas(cliente, pendiente["id"])) == 2
    cliente.patch(f"{A}/cuentas/{cuenta['id']}", json={"activa": True})
    assert confirmar(cliente, pendiente["id"]).status_code == 200


def test_filas_incluyen_el_movimiento_candidato_solo_del_usuario(cliente, cliente_b, cuenta):
    manual = cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-01", "importe": "-45000.00",
        "descripcion": "Supermercado manual"}).json()
    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo([("02/03/2026", "COMPRA SUPERMERCADO", "-45.000,00", "")]))
    fila = filas(cliente, imp["id"])[0]
    assert fila["estado"] == "posible_duplicada" and fila["transaccion_candidata_id"] == manual["id"]
    assert fila["candidata"] == {"fecha": "2026-03-01", "descripcion": "Supermercado manual",
                                 "importe": "-45000.00"}
    # una fila sin candidato no la trae, y otro usuario no ve nada de la importación
    imp2 = previa(cliente, cuenta, p, csv_signo([("05/03/2026", "OTRA COSA", "-1.000,00", "")]))
    assert filas(cliente, imp2["id"])[0]["candidata"] is None
    assert cliente_b.get(f"{A}/importaciones/{imp['id']}/filas").status_code == 404


def test_candidata_anulada_tras_la_previa_ya_no_se_ofrece(cliente, cuenta):
    manual = cliente.post(f"{A}/transacciones", json={
        "cuenta_id": cuenta["id"], "fecha": "2026-03-01", "importe": "-45000.00",
        "descripcion": "Supermercado manual"}).json()
    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo([("02/03/2026", "COMPRA SUPERMERCADO", "-45.000,00", "")]))
    assert filas(cliente, imp["id"])[0]["candidata"]["descripcion"] == "Supermercado manual"
    assert cliente.delete(f"{A}/transacciones/{manual['id']}").status_code == 204
    fila = filas(cliente, imp["id"])[0]
    assert fila["estado"] == "posible_duplicada" and fila["candidata"] is None
