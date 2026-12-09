from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.comun import mes_a_fecha
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.resumenes import servicio
from app.modulos.resumenes.esquemas import GenerarIn, PreviaIAOut, ResumenOut

router = APIRouter(prefix="/resumenes", tags=["resumenes"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]



@router.get("/{mes}", response_model=ResumenOut)
def leer(mes: str, sesion: Ses, usuario: Usr):
    """Lo guardado y si sigue vigente; sin texto si aún no se generó. Nunca llama a la IA."""
    return servicio.obtener(sesion, usuario, mes_a_fecha(mes))


# Las rutas siguientes no usan la sesión por petición: la IA no se llama con una transacción abierta.


@router.post("/{mes}/previa", response_model=PreviaIAOut)
def previa(mes: str, request: Request, usuario: Usr):
    e = request.app.state
    return servicio.previa(e.fabrica, e.ia, usuario, mes_a_fecha(mes))


@router.post("/{mes}/generar", response_model=ResumenOut)
def generar(mes: str, datos: GenerarIn, request: Request, usuario: Usr):
    e = request.app.state
    return servicio.generar(e.fabrica, e.ia, e.umbrales, usuario, mes_a_fecha(mes),
                            usar_ia=datos.usar_ia, aprobadas=frozenset(datos.aprobadas))
