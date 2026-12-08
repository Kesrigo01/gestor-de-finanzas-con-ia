"""Semilla idempotente: usuario local y categorías básicas (nombres editables)."""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import USUARIO_LOCAL_ID

CATEGORIAS_BASE = {
    "gasto": [
        "Vivienda", "Servicios", "Alimentación", "Transporte", "Salud", "Educación",
        "Entretenimiento", "Ropa", "Suscripciones", "Otros gastos",
    ],
    "ingreso": ["Salario", "Otros ingresos"],
}


def sembrar(conexion: Connection, usuario_id=USUARIO_LOCAL_ID) -> None:
    conexion.execute(
        text("INSERT INTO usuarios (id, nombre) VALUES (:id, 'Usuario local') "
             "ON CONFLICT (id) DO NOTHING"),
        {"id": usuario_id},
    )
    for naturaleza, nombres in CATEGORIAS_BASE.items():
        for nombre in nombres:
            conexion.execute(
                text("INSERT INTO categorias (usuario_id, nombre, naturaleza) "
                     "VALUES (:u, :n, :nat) ON CONFLICT (usuario_id, naturaleza, nombre) "
                     "DO NOTHING"),
                {"u": usuario_id, "n": nombre, "nat": naturaleza},
            )
