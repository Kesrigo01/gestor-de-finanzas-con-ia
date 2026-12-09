"""Revisión de seguridad de la t5: IA bloqueada, coherencia con los hechos, candado por mes,
recálculo bajo bloqueo y frontera de la tendencia."""

import json
import threading
from contextlib import contextmanager

import pytest
from sqlalchemy import text

from app.config import USUARIO_LOCAL_ID
from pruebas.api.helpers import A
from pruebas.api.helpers_ia import categorias, consumo
from pruebas.api.helpers_t5 import (
    MES,
    aprobadas,
    gasto,
    generar_consejos,
    generar_resumen,
    ingreso,
    previa_consejos,
    previa_resumen,
    redactor,
    sembrar_exceso,
)

PLANTILLA_RESUMEN = ("En {{mes}} entraron {{ingreso_total}} y salieron {{gasto_total}}, con un saldo "
                     "de {{balance}}.")
PLANTILLA_EXCESO = "Su gasto en {{categoria}} de {{mes}} fue {{gasto}}, sobre el promedio de {{promedio}}."


@pytest.fixture
def cuenta_ia(cliente_ia):
    return cliente_ia.post(f"{A}/cuentas", json={"nombre": "Principal", "tipo": "ahorros"}).json()


def bloquear_ia(c, ia_falsa):
    """Una llamada que cuesta más que su reserva bloquea la IA este mes (arquitectura §9)."""
    ia_falsa.tokens_entrada, ia_falsa.tokens_salida = 50_000_000, 1000
    ia_falsa.por_defecto = redactor(PLANTILLA_RESUMEN)
    generar_resumen(c, usar_ia=True, aprobadas_=aprobadas(previa_resumen(c)))
    assert consumo(c)["estado"] == "bloqueada"
    ia_falsa.solicitudes.clear()


# -- hallazgo 1: «bloqueada» ------------------------------------------------------------------
def test_resumen_con_ia_bloqueada_usa_plantilla_y_no_da_500(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    cats = categorias(cliente_ia)
    ingreso(cliente_ia, cuenta_ia, MES, "1000000.00")
    gasto(cliente_ia, cuenta_ia, MES, "10000.00", cats["Transporte"])
    bloquear_ia(cliente_ia, ia_falsa)
    p = previa_resumen(cliente_ia)
    assert (p["ia_estado"], p["solicitudes"]) == ("bloqueada", [])
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=["x"])
    assert r.status_code == 200, r.text
    assert (r.json()["ia_estado"], r.json()["origen"]) == ("bloqueada", "plantilla")
    assert cliente_ia.get(f"{A}/resumenes/{MES}").json()["ia_estado"] == "bloqueada"
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT ia_estado FROM resumenes")).scalar() == "bloqueada"
    assert ia_falsa.solicitudes == []


def test_consejos_con_ia_bloqueada_guarda_plantillas_y_responde_200(cliente_ia, cuenta_ia, ia_falsa):
    sembrar_exceso(cliente_ia, cuenta_ia)
    bloquear_ia(cliente_ia, ia_falsa)
    p = previa_consejos(cliente_ia)
    assert (p["ia_estado"], p["solicitudes"]) == ("bloqueada", [])
    r = generar_consejos(cliente_ia, usar_ia=True, aprobadas_=["x"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ia_estado"] == "bloqueada" and [i["origen"] for i in d["items"]] == ["plantilla"]
    assert ia_falsa.solicitudes == []


# -- hallazgo 3: coherencia con los hechos ----------------------------------------------------
def test_resumen_de_la_ia_que_contradice_los_hechos_cae_a_plantilla(cliente_ia, cuenta_ia, ia_falsa):
    cats = categorias(cliente_ia)
    ingreso(cliente_ia, cuenta_ia, "2026-09", "2000000.00")
    gasto(cliente_ia, cuenta_ia, "2026-09", "100000.00", cats["Alimentación"])
    ingreso(cliente_ia, cuenta_ia, MES, "2000000.00")
    gasto(cliente_ia, cuenta_ia, MES, "300000.00", cats["Alimentación"])  # el gasto SUBE
    p = previa_resumen(cliente_ia)
    assert p["solicitudes"][0]["entrada"]["hechos"]["gasto"] == "sube"
    ia_falsa.por_defecto = redactor("En {{mes}} el gasto bajó {{gasto_dif}}; entraron {{ingreso_total}}, "
                                    "salieron {{gasto_total}} y quedó {{balance}}.")
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(p)).json()
    assert (r["origen"], r["ia_estado"]) == ("plantilla", "respuesta_invalida")
    assert "subió" in r["texto"]
    # el mismo texto con el verbo correcto sí se acepta
    ia_falsa.por_defecto = redactor("En {{mes}} el gasto subió {{gasto_dif}}; entraron {{ingreso_total}}, "
                                    "salieron {{gasto_total}} y quedó {{balance}}.")
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=aprobadas(p)).json()
    assert (r["origen"], r["ia_estado"]) == ("ia", "usada")


def test_consejo_de_la_ia_que_dice_que_el_gasto_bajo_cae_a_plantilla(cliente_ia, cuenta_ia, ia_falsa):
    sembrar_exceso(cliente_ia, cuenta_ia)
    ia_falsa.por_defecto = redactor("Su gasto en {{categoria}} bajó a {{gasto}} frente al promedio de "
                                    "{{promedio}}.")
    r = generar_consejos(cliente_ia, usar_ia=True, aprobadas_=aprobadas(previa_consejos(cliente_ia))).json()
    assert (r["items"][0]["origen"], r["ia_estado"]) == ("plantilla", "respuesta_invalida")


def test_la_frontera_de_estable_llega_a_los_hechos_de_la_previa(cliente_ia, cuenta_ia):
    # 100000 -> 101960 es +1,96 % (SQL lo redondea a 2,0): sube; 101940 es +1,94 % (1,9): estable
    for (antes, despues), importe, esperado in ((("2025-05", "2025-06"), "101960.00", "sube"),
                                                 (("2025-07", "2025-08"), "101940.00", "estable")):
        gasto(cliente_ia, cuenta_ia, antes, "100000.00")
        gasto(cliente_ia, cuenta_ia, despues, importe)
        h = previa_resumen(cliente_ia, despues)["solicitudes"][0]["entrada"]["hechos"]
        assert h["gasto"] == esperado, (importe, h)


# -- hallazgo 6: candado por mes --------------------------------------------------------------
@contextmanager
def candado(motor, proposito, mes):
    conexion = motor.connect().execution_options(isolation_level="AUTOCOMMIT")
    clave = f"generar:{proposito}:{USUARIO_LOCAL_ID}:{mes}"
    conexion.execute(text("SELECT pg_advisory_lock(hashtextextended(:k, 0))"), {"k": clave})
    try:
        yield
    finally:
        conexion.execute(text("SELECT pg_advisory_unlock(hashtextextended(:k, 0))"), {"k": clave})
        conexion.close()


def test_resumen_con_ia_no_se_genera_dos_veces_a_la_vez(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    ingreso(cliente_ia, cuenta_ia, MES, "1000000.00")
    gasto(cliente_ia, cuenta_ia, MES, "10000.00")
    ia_falsa.por_defecto = redactor(PLANTILLA_RESUMEN)
    ap = aprobadas(previa_resumen(cliente_ia))
    with candado(motor_prop, "resumen", MES):
        r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=ap)
        assert r.status_code == 409 and r.json()["codigo"] == "generacion_en_curso"
        assert generar_resumen(cliente_ia).status_code == 200  # sin IA no se bloquea
    assert ia_falsa.solicitudes == []
    assert generar_resumen(cliente_ia, usar_ia=True, aprobadas_=ap).status_code == 200  # liberado
    assert len(ia_falsa.solicitudes) == 1


def test_consejos_con_ia_no_se_generan_dos_veces_a_la_vez(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    sembrar_exceso(cliente_ia, cuenta_ia)
    ia_falsa.por_defecto = redactor(PLANTILLA_EXCESO)
    ap = aprobadas(previa_consejos(cliente_ia))
    with candado(motor_prop, "consejo", MES):
        r = generar_consejos(cliente_ia, usar_ia=True, aprobadas_=ap)
        assert r.status_code == 409 and r.json()["codigo"] == "generacion_en_curso"
    assert ia_falsa.solicitudes == []
    assert generar_consejos(cliente_ia, usar_ia=True, aprobadas_=ap).status_code == 200


def test_dos_envios_simultaneos_solo_uno_llega_a_la_ia(cliente_ia, cuenta_ia, ia_falsa):
    ingreso(cliente_ia, cuenta_ia, MES, "1000000.00")
    gasto(cliente_ia, cuenta_ia, MES, "10000.00")
    ia_falsa.por_defecto = redactor(PLANTILLA_RESUMEN)
    ia_falsa.espera = threading.Event()
    ap = aprobadas(previa_resumen(cliente_ia))
    estados: list[int] = []
    hilo = threading.Thread(
        target=lambda: estados.append(generar_resumen(cliente_ia, usar_ia=True, aprobadas_=ap).status_code))
    hilo.start()
    assert ia_falsa.entro.wait(10)  # el primero ya está dentro de la llamada a la IA
    segundo = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=ap)
    ia_falsa.espera.set()
    hilo.join(20)
    assert segundo.status_code == 409 and estados == [200] and len(ia_falsa.solicitudes) == 1


# -- hallazgo 5: recálculo bajo el bloqueo ----------------------------------------------------
def _insertar_gasto(motor, cuenta_id, categoria_id, importe):
    with motor.begin() as c:
        c.execute(text(
            "INSERT INTO transacciones (usuario_id, cuenta_id, categoria_id, fecha, importe, tipo, "
            "descripcion, comercio_normalizado, origen, origen_categoria) VALUES (:u, :c, :k, :f, :i, "
            "'gasto', 'INSERTADO DURANTE LA IA', 'INSERTADO DURANTE LA IA', 'manual', 'manual')"),
            {"u": USUARIO_LOCAL_ID, "c": cuenta_id, "k": categoria_id, "f": f"{MES}-20", "i": importe})


def test_resumen_guarda_las_cifras_de_despues_de_la_llamada_a_la_ia(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    cats = categorias(cliente_ia)
    ingreso(cliente_ia, cuenta_ia, MES, "1000000.00")
    gasto(cliente_ia, cuenta_ia, MES, "10000.00", cats["Transporte"])
    ap = aprobadas(previa_resumen(cliente_ia))

    def responder(solicitud):  # el movimiento llega mientras la IA «piensa»
        _insertar_gasto(motor_prop, cuenta_ia["id"], cats["Transporte"], "-5000.00")
        return json.dumps({"plantilla": PLANTILLA_RESUMEN})

    ia_falsa.por_defecto = responder
    r = generar_resumen(cliente_ia, usar_ia=True, aprobadas_=ap).json()
    assert (r["origen"], r["estado"], r["datos"]["gasto"]) == ("ia", "vigente", "15000.00")
    assert "$ 15.000" in r["texto"]


def test_consejo_guarda_la_evidencia_de_despues_de_la_llamada_a_la_ia(cliente_ia, cuenta_ia, ia_falsa, motor_prop):
    cat, _ = sembrar_exceso(cliente_ia, cuenta_ia)
    ap = aprobadas(previa_consejos(cliente_ia))

    def responder(solicitud):
        _insertar_gasto(motor_prop, cuenta_ia["id"], cat, "-20000.00")
        return json.dumps({"plantilla": PLANTILLA_EXCESO})

    ia_falsa.por_defecto = responder
    r = generar_consejos(cliente_ia, usar_ia=True, aprobadas_=ap).json()
    [c] = r["items"]
    valores = {v["clave"]: v["valor"] for v in c["evidencia"]["valores"]}
    assert valores["gasto"] == "320000.00" and r["estado"] == "vigente"
    assert "$ 320.000" in c["texto"] and c["origen"] == "ia"
