"""Exporta el esquema OpenAPI de la API (sin base de datos ni servidor) a un archivo JSON.

Uso: python scripts/exportar_openapi.py SALIDA.json
La URL de la base es solo de relleno: el motor de SQLAlchemy no se conecta al crearse.
En producción `/openapi.json` está desactivado; por eso el esquema se exporta desde aquí.
"""

import json
import sys

from app.config import Config
from app.main import crear_app


def esquema() -> dict:
    config = Config(database_url="postgresql+psycopg://nadie:nadie@localhost/nadie")
    return crear_app(config).openapi()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("uso: python scripts/exportar_openapi.py SALIDA.json")
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        json.dump(esquema(), f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
