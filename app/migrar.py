"""Servicio de un solo uso: rol de aplicación, migraciones, permisos y semilla.

Corre con el rol propietario (DATABASE_URL_MIGRACION). El rol de aplicación
(APP_DB_USER / APP_DB_PASSWORD) recibe solo DML: sin DDL, sin crear objetos.
"""

import os
import re
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, text

from app.semilla import sembrar

RAIZ = Path(__file__).resolve().parent.parent
_IDENT = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def migrar(url_propietario: str, rol_app: str, clave_app: str) -> None:
    if not _IDENT.match(rol_app):
        raise ValueError("APP_DB_USER inválido")
    motor = create_engine(url_propietario, hide_parameters=True, isolation_level="AUTOCOMMIT")
    with motor.connect() as c:
        existe = c.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": rol_app})
        verbo = "ALTER" if existe.scalar() else "CREATE"
        # La contraseña va como literal escapado por el servidor (format %L); nunca se imprime.
        sentencia = c.execute(
            text("SELECT format(CAST(:plantilla AS text), CAST(:clave AS text))"),
            {"plantilla": f'{verbo} ROLE "{rol_app}" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE '
                          "PASSWORD %L", "clave": clave_app},
        ).scalar_one()
        c.execute(text(sentencia))

    cfg = AlembicConfig(str(RAIZ / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ / "migraciones"))
    cfg.attributes["url"] = url_propietario
    command.upgrade(cfg, "head")

    with motor.connect() as c:
        bd = c.execute(text("SELECT quote_ident(current_database())")).scalar_one()  # ya escapado
        c.execute(text(f"REVOKE ALL ON DATABASE {bd} FROM PUBLIC"))
        c.execute(text(f'GRANT CONNECT ON DATABASE {bd} TO "{rol_app}"'))
        c.execute(text(f'GRANT USAGE ON SCHEMA public TO "{rol_app}"'))
        c.execute(text(f'REVOKE CREATE ON SCHEMA public FROM "{rol_app}"'))
        c.execute(text(
            f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "{rol_app}"'
        ))
        c.execute(text(f'REVOKE ALL ON alembic_version FROM "{rol_app}"'))
    with motor.begin() as c:
        sembrar(c)
    motor.dispose()


def main() -> None:
    migrar(
        os.environ["DATABASE_URL_MIGRACION"],
        os.environ["APP_DB_USER"],
        os.environ["APP_DB_PASSWORD"],
    )
    print("Migración y semilla completadas.")


if __name__ == "__main__":
    main()
