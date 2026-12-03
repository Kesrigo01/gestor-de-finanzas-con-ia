from uuid import UUID

from app.comun import Dinero, Esquema


class PresupuestoIn(Esquema):
    importe: Dinero


class PresupuestoOut(Esquema):
    categoria_id: UUID
    mes: str
    importe: Dinero
