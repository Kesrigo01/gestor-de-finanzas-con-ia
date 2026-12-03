"""Atomicidad e importaciones simultáneas contra PostgreSQL real."""

import threading
from uuid import uuid4

import pytest
from sqlalchemy import text

from pruebas.api.helpers import confirmar, crear_perfil, filas, previa, transacciones
from pruebas.conftest import hacer_cliente
from pruebas.datos.csvs import BASE, csv_signo

A = "/api/v1"


def _concurrente(bd, funciones):
    """Ejecuta cada función con su propio cliente, todas a la vez (barrera).

    Los clientes se crean y se calientan en serie: FastAPI construye cada ruta de forma perezosa
    en la primera petición y los routers de módulo se comparten entre aplicaciones, de modo que
    construirlas a la vez desde varios hilos (algo que solo ocurre aquí, con varias aplicaciones)
    produce `UnsupportedFieldAttributeWarning` por carrera. La concurrencia probada es la de la base.
    """
    clientes = [hacer_cliente(bd) for _ in funciones]
    for c in clientes:
        assert confirmar(c, str(uuid4())).status_code == 404  # caliente la ruta
    barrera = threading.Barrier(len(funciones))
    resultados = [None] * len(funciones)

    def correr(i, f):
        barrera.wait(timeout=10)
        resultados[i] = f(clientes[i])

    hilos = [threading.Thread(target=correr, args=(i, f)) for i, f in enumerate(funciones)]
    try:
        [h.start() for h in hilos]
        [h.join(timeout=60) for h in hilos]
    finally:
        for c in clientes:
            c.__exit__(None, None, None)
    return resultados


def test_confirmacion_atomica_si_falla_a_mitad(cliente, cuenta, monkeypatch, motor_prop):
    from app.modulos.importacion import servicio

    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo(BASE))
    original, llamadas = servicio.comercio_normalizado, []

    def falla_a_la_tercera(t):
        llamadas.append(t)
        if len(llamadas) == 3:
            raise RuntimeError("fallo simulado")
        return original(t)

    monkeypatch.setattr(servicio, "comercio_normalizado", falla_a_la_tercera)
    r = confirmar(cliente, imp["id"])
    assert r.status_code == 500 and r.json()["codigo"] == "error_interno"
    monkeypatch.undo()
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT count(*) FROM transacciones")).scalar() == 0
        assert c.execute(text("SELECT estado FROM importaciones WHERE id=:i"), {"i": imp["id"]}).scalar() == "previa"
    assert len(filas(cliente, imp["id"])) == 3  # las filas temporales siguen ahí
    assert confirmar(cliente, imp["id"]).status_code == 200  # y se puede reintentar
    assert len(transacciones(cliente)) == 3


def test_misma_importacion_confirmada_a_la_vez(limpia, cliente, cuenta):
    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo(BASE))
    res = _concurrente(limpia, [lambda c: confirmar(c, imp["id"])] * 4)
    assert [r.status_code for r in res] == [200] * 4
    assert len({r.text for r in res}) == 1  # mismo resultado
    assert len(transacciones(cliente)) == 3


def test_mismo_archivo_en_dos_previas_confirmado_a_la_vez(limpia, cliente, cuenta):
    p = crear_perfil(cliente)
    contenido = csv_signo(BASE)
    ids = [previa(cliente, cuenta, p, contenido)["id"] for _ in range(3)]
    res = _concurrente(limpia, [lambda c, i=i: confirmar(c, i) for i in ids])
    codigos = sorted(r.status_code for r in res)
    assert codigos == [200, 409, 409]
    assert {r.json().get("codigo") for r in res if r.status_code == 409} == {"archivo_duplicado"}
    assert len(transacciones(cliente)) == 3


def test_archivos_solapados_confirmados_a_la_vez_no_duplican(limpia, cliente, cuenta):
    p = crear_perfil(cliente)
    igual = ("01/03/2026", "COMPRA CAFE", "-5.000,00", "")
    f1 = csv_signo([igual, igual, ("02/03/2026", "UNO", "-1,00", "")])
    f2 = csv_signo([igual, igual, ("03/03/2026", "DOS", "-2,00", "")])
    f3 = csv_signo([igual, ("04/03/2026", "TRES", "-3,00", "")])
    ids = [previa(cliente, cuenta, p, f)["id"] for f in (f1, f2, f3)]
    res = _concurrente(limpia, [lambda c, i=i: confirmar(c, i) for i in ids])
    assert [r.status_code for r in res] == [200, 200, 200]
    descs = sorted(t["descripcion"] for t in transacciones(cliente))
    assert descs == ["COMPRA CAFE", "COMPRA CAFE", "DOS", "TRES", "UNO"]  # 2 cafés, sin duplicar


def test_restriccion_unica_es_la_garantia_final(limpia, cliente, cuenta, motor_prop):
    """Aunque se evite el bloqueo, la base impide dos filas con la misma (cuenta, huella, ocurrencia)."""
    p = crear_perfil(cliente)
    confirmar(cliente, previa(cliente, cuenta, p, csv_signo(BASE))["id"])
    with motor_prop.begin() as c:
        c.execute(text("SELECT huella FROM transacciones LIMIT 1"))
        with pytest.raises(Exception, match="transacciones_cuenta_id_huella_ocurrencia_key"):
            c.execute(text(
                "INSERT INTO transacciones (usuario_id,cuenta_id,fecha,importe,tipo,descripcion,origen,huella,ocurrencia) "
                "SELECT usuario_id,cuenta_id,fecha,importe,tipo,descripcion,origen,huella,ocurrencia "
                "FROM transacciones LIMIT 1"))


def test_purga_no_toca_una_importacion_bloqueada_por_otra_transaccion(cliente, cuenta, motor_prop,
                                                                      bd_principal):
    """Dos transacciones reales: la que confirma retiene el bloqueo y la purga la salta."""
    from sqlalchemy.orm import sessionmaker

    from app.db import crear_motor
    from app.modulos.importacion import servicio

    p = crear_perfil(cliente)
    imp = previa(cliente, cuenta, p, csv_signo(BASE))
    with motor_prop.begin() as c:
        c.execute(text("UPDATE importaciones SET expira_en = now() - interval '1 minute' WHERE id=:i"),
                  {"i": imp["id"]})
    motor = crear_motor(bd_principal["url_app"])
    fabrica = sessionmaker(motor)
    try:
        with fabrica.begin() as s1:  # "confirmación" en curso: retiene FOR UPDATE
            import uuid

            from app.config import USUARIO_LOCAL_ID
            servicio.obtener_importacion(s1, USUARIO_LOCAL_ID, uuid.UUID(imp["id"]), bloquear=True)
            with fabrica.begin() as s2:
                assert servicio.purgar_vencidas(s2) == 0  # no espera ni la descarta
            assert len(filas(cliente, imp["id"])) == 3
        # liberada: ahora sí se purga
        with fabrica.begin() as s3:
            assert servicio.purgar_vencidas(s3) == 1
    finally:
        motor.dispose()
    assert cliente.get(f"{A}/importaciones/{imp['id']}").json()["estado"] == "descartada"
    assert filas(cliente, imp["id"]) == []
