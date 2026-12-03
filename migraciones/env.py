"""Entorno de Alembic. Usa el rol propietario (DATABASE_URL_MIGRACION)."""

import os

from alembic import context
from sqlalchemy import create_engine

url = context.config.attributes.get("url") or os.environ["DATABASE_URL_MIGRACION"]
motor = create_engine(url, hide_parameters=True)

with motor.connect() as conexion:
    context.configure(connection=conexion, target_metadata=None)
    with context.begin_transaction():
        context.run_migrations()
motor.dispose()
