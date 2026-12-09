from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.comun import mes_a_fecha
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.prediccion import servicio
from app.modulos.prediccion.esquemas import PrediccionOut

router = APIRouter(prefix="/predicciones", tags=["predicciones"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


@router.get("/{mes}", response_model=PrediccionOut)
def leer(mes: str, request: Request, sesion: Ses, usuario: Usr):
    """Lo guardado (`sin_generar` si no hay) y su estado. Un mes que ya empezó queda congelado."""
    return servicio.obtener(sesion, usuario, mes_a_fecha(mes), request.app.state.umbrales)


@router.post("/{mes}/generar", response_model=PrediccionOut)
def generar(mes: str, request: Request, sesion: Ses, usuario: Usr):
    """Calcula y guarda la predicción; solo el mes siguiente al actual. No usa IA."""
    return servicio.generar(sesion, usuario, mes_a_fecha(mes), request.app.state.umbrales)
