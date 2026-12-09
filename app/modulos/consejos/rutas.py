from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.comun import mes_a_fecha
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.consejos import servicio
from app.modulos.consejos.esquemas import ConsejoOut, ConsejosOut, EstadoIn, GenerarIn, PreviaIAOut

router = APIRouter(prefix="/consejos", tags=["consejos"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


@router.get("", response_model=ConsejosOut)
def leer(request: Request, sesion: Ses, usuario: Usr, mes: Annotated[str, Query(description="AAAA-MM")]):
    """Consejos guardados del mes y si siguen vigentes. Nunca llama a la IA."""
    return servicio.listar(sesion, usuario, mes_a_fecha(mes), request.app.state.umbrales)


@router.patch("/{consejo_id}", response_model=ConsejoOut)
def cambiar(consejo_id: UUID, datos: EstadoIn, sesion: Ses, usuario: Usr):
    """Descartar o restaurar. Un consejo obsoleto no se puede cambiar."""
    c = servicio.cambiar_estado(sesion, usuario, consejo_id, datos.estado)
    return servicio.a_dict(c)


# Sin la sesión por petición: la IA no se llama con una transacción abierta.


@router.post("/{mes}/previa", response_model=PreviaIAOut)
def previa(mes: str, request: Request, usuario: Usr):
    e = request.app.state
    return servicio.previa(e.fabrica, e.ia, e.umbrales, usuario, mes_a_fecha(mes))


@router.post("/{mes}/generar", response_model=ConsejosOut)
def generar(mes: str, datos: GenerarIn, request: Request, usuario: Usr):
    e = request.app.state
    return servicio.generar(e.fabrica, e.ia, e.umbrales, usuario, mes_a_fecha(mes),
                            usar_ia=datos.usar_ia, aprobadas=frozenset(datos.aprobadas))
