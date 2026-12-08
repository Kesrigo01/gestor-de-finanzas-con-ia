"""Dependencias comunes. `obtener_usuario_actual` es el único punto a sustituir (ADR, camino a AWS)."""

from uuid import UUID

from fastapi import Request

from app.config import obtener_config


def obtener_usuario_actual(request: Request) -> UUID:
    """Sin inicio de sesión en el MVP: devuelve el usuario local. Nunca viene del cliente."""
    config = getattr(request.app.state, "config", None) or obtener_config()
    return config.usuario_local_id
