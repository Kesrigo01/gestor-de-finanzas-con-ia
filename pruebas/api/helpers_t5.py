"""Datos sintéticos y ayudas para probar resúmenes y consejos (t5)."""

import json
from decimal import Decimal

from app.formato import cop
from pruebas.api.helpers import A
from pruebas.api.helpers_ia import categorias, crear_tx

MESES_BASE = ["2026-07", "2026-08", "2026-09"]
MES = "2026-10"  # completo (hoy es posterior); los meses de prueba nunca son el mes en curso


def gasto(c, cuenta, mes, importe, categoria=None, descripcion=None, dia=10):
    """Sin descripción, cada mes usa un comercio distinto: así no se forma un cargo recurrente."""
    descripcion = descripcion or f"COMPRA SINTETICA {chr(65 + int(mes[5:7]))}{chr(75 + int(mes[5:7]))}"
    extra = {"categoria_id": categoria} if categoria else {}
    return crear_tx(c, cuenta, descripcion, importe=f"-{importe}", fecha=f"{mes}-{dia:02d}", **extra)


def ingreso(c, cuenta, mes, importe, dia=2):
    return crear_tx(c, cuenta, "PAGO NOMINA SINTETICA", importe=importe, fecha=f"{mes}-{dia:02d}")


def sembrar_exceso(c, cuenta, nombre="Alimentación", base="250000.00", mes="300000.00"):
    """Tres meses previos con `base` y octubre con `mes` en una categoría. Devuelve (id, ids de octubre)."""
    cat = categorias(c)[nombre]
    for m in MESES_BASE:
        gasto(c, cuenta, m, base, cat)
    octubre = [gasto(c, cuenta, MES, mes, cat)["id"]]
    return cat, octubre


def aprobadas(previa: dict) -> list[str]:
    return [s["huella"] for s in previa["solicitudes"]]


def previa_resumen(c, mes=MES):
    r = c.post(f"{A}/resumenes/{mes}/previa")
    assert r.status_code == 200, r.text
    return r.json()


def generar_resumen(c, mes=MES, usar_ia=False, aprobadas_=None):
    cuerpo = {"usar_ia": usar_ia, "aprobadas": aprobadas_ or []}
    return c.post(f"{A}/resumenes/{mes}/generar", json=cuerpo)


def previa_consejos(c, mes=MES):
    r = c.post(f"{A}/consejos/{mes}/previa")
    assert r.status_code == 200, r.text
    return r.json()


def generar_consejos(c, mes=MES, usar_ia=False, aprobadas_=None):
    return c.post(f"{A}/consejos/{mes}/generar", json={"usar_ia": usar_ia, "aprobadas": aprobadas_ or []})


def listar_consejos(c, mes=MES):
    r = c.get(f"{A}/consejos", params={"mes": mes})
    assert r.status_code == 200, r.text
    return r.json()


def redactor(plantilla: str):
    """Respuesta del proveedor falso: siempre la misma plantilla."""
    return lambda solicitud: json.dumps({"plantilla": plantilla})


def mostrado(valor: str) -> str:
    return cop(Decimal(valor))
