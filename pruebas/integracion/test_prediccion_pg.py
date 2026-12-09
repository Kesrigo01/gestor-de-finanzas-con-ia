"""Predicciones con PostgreSQL real: restricciones de la migración 0003 y generación simultánea."""

import threading
from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import USUARIO_LOCAL_ID
from app.modulos.tablero import servicio as tablero
from pruebas.api.helpers import A
from pruebas.api.helpers_ia import categorias, crear_tx

INSERT = text("""
INSERT INTO predicciones (usuario_id, mes, ambito, categoria_id, metodo, valor, minimo, maximo,
                          meses_historia, datos_hash)
VALUES (:u, '2026-12-01', :ambito, :cat, 'x', :valor, :minimo, :maximo, :n, repeat('a', 64))""")


def fila(**kw):
    return {"u": USUARIO_LOCAL_ID, "ambito": "total", "cat": None, "valor": 10, "minimo": 5,
            "maximo": 20, "n": 3, **kw}


def insertar(motor, **kw):
    with motor.begin() as c:
        c.execute(INSERT, fila(**kw))


def test_total_y_sin_categoria_conviven_pero_no_se_repiten(cliente, motor_prop):
    insertar(motor_prop)
    insertar(motor_prop, ambito="sin_categoria")
    for ambito in ("total", "sin_categoria"):
        with pytest.raises(IntegrityError):
            insertar(motor_prop, ambito=ambito)


def test_ambito_y_categoria_son_coherentes(cliente, motor_prop):
    cat = categorias(cliente)["Salud"]
    with pytest.raises(IntegrityError):
        insertar(motor_prop, ambito="categoria", cat=None)
    with pytest.raises(IntegrityError):
        insertar(motor_prop, ambito="total", cat=cat)
    with pytest.raises(IntegrityError):
        insertar(motor_prop, ambito="otro")
    insertar(motor_prop, ambito="categoria", cat=cat)


@pytest.mark.parametrize("cambio", [{"valor": -1}, {"minimo": 50}, {"maximo": 1}, {"n": 25}, {"n": -1}])
def test_cifras_incoherentes_se_rechazan(cliente, motor_prop, cambio):
    with pytest.raises(IntegrityError):
        insertar(motor_prop, **cambio)


def test_la_categoria_debe_ser_del_mismo_usuario(cliente, cliente_b, motor_prop):
    ajena = cliente_b.post(f"{A}/categorias", json={"nombre": "Ajena", "naturaleza": "gasto"}).json()["id"]
    with pytest.raises(IntegrityError):
        insertar(motor_prop, ambito="categoria", cat=ajena)


def test_generaciones_simultaneas_no_duplican_ni_fallan(cliente, motor_prop, monkeypatch):
    monkeypatch.setattr(tablero, "hoy", lambda: date(2026, 11, 15))
    cuenta = cliente.post(f"{A}/cuentas", json={"nombre": "Principal", "tipo": "ahorros"}).json()
    cat = categorias(cliente)["Salud"]
    for i, mes in enumerate(("2026-08", "2026-09", "2026-10")):
        crear_tx(cliente, cuenta, f"TIENDA {i}", importe="-1000.00", fecha=f"{mes}-28", categoria_id=cat)
    codigos = []

    def generar():
        codigos.append(cliente.post(f"{A}/predicciones/2026-12/generar").status_code)

    hilos = [threading.Thread(target=generar) for _ in range(6)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert codigos == [200] * 6
    with motor_prop.connect() as c:
        assert c.execute(text("SELECT count(*) FROM predicciones")).scalar() == 2
