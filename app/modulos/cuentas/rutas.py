from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.comun import Pagina, limite_query
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.cuentas import servicio
from app.modulos.cuentas.esquemas import CuentaIn, CuentaOut, CuentaPatch

router = APIRouter(prefix="/cuentas", tags=["cuentas"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


@router.get("", response_model=Pagina[CuentaOut])
def listar(sesion: Ses, usuario: Usr, limite: Annotated[int, Depends(limite_query)],
           cursor: str | None = None):
    items, sig = servicio.listar(sesion, usuario, limite, cursor)
    return Pagina[CuentaOut](items=[CuentaOut.model_validate(i) for i in items], siguiente=sig)


@router.post("", status_code=201, response_model=CuentaOut)
def crear(datos: CuentaIn, sesion: Ses, usuario: Usr):
    return servicio.crear(sesion, usuario, datos)


@router.patch("/{cuenta_id}", response_model=CuentaOut)
def editar(cuenta_id: UUID, datos: CuentaPatch, sesion: Ses, usuario: Usr):
    return servicio.editar(sesion, usuario, cuenta_id, datos)
