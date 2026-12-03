from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.comun import Pagina, fecha_a_mes, limite_query, mes_a_fecha
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.presupuestos import servicio
from app.modulos.presupuestos.esquemas import PresupuestoIn, PresupuestoOut

router = APIRouter(prefix="/presupuestos", tags=["presupuestos"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


def _salida(p) -> PresupuestoOut:
    return PresupuestoOut(categoria_id=p.categoria_id, mes=fecha_a_mes(p.mes), importe=p.importe)


@router.get("", response_model=Pagina[PresupuestoOut])
def listar(sesion: Ses, usuario: Usr, mes: str, limite: Annotated[int, Depends(limite_query)],
           cursor: str | None = None):
    items, sig = servicio.listar(sesion, usuario, mes_a_fecha(mes), limite, cursor)
    return Pagina[PresupuestoOut](items=[_salida(i) for i in items], siguiente=sig)


@router.put("/{categoria_id}/{mes}", response_model=PresupuestoOut)
def guardar(categoria_id: UUID, mes: str, datos: PresupuestoIn, sesion: Ses, usuario: Usr):
    return _salida(servicio.guardar(sesion, usuario, categoria_id, mes_a_fecha(mes), datos.importe))
