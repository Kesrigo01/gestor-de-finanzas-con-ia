from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.comun import Pagina, limite_query
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.clasificacion import servicio as clasificacion
from app.modulos.movimientos import servicio
from app.modulos.movimientos.esquemas import (
    AceptarSugerenciaIn,
    Tipo,
    TransaccionIn,
    TransaccionOut,
    TransaccionPatch,
)

_SUGERENCIA_POR_DEFECTO = AceptarSugerenciaIn()
router = APIRouter(prefix="/transacciones", tags=["transacciones"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


@router.get("", response_model=Pagina[TransaccionOut])
def listar(
    sesion: Ses, usuario: Usr, limite: Annotated[int, Depends(limite_query)],
    cursor: str | None = None, desde: date | None = None, hasta: date | None = None,
    cuenta_id: UUID | None = None, categoria_id: UUID | None = None, tipo: Tipo | None = None,
    texto: Annotated[str | None, Query(max_length=100)] = None, sin_categoria: bool = False,
    incluir_anuladas: bool = False, con_sugerencia: bool = False,
):
    items, sig = servicio.listar(
        sesion, usuario, limite, cursor, desde=desde, hasta=hasta, cuenta_id=cuenta_id,
        categoria_id=categoria_id, tipo=tipo, texto=texto, sin_categoria=sin_categoria,
        incluir_anuladas=incluir_anuladas, con_sugerencia=con_sugerencia,
    )
    return Pagina[TransaccionOut](
        items=[TransaccionOut.model_validate(i) for i in items], siguiente=sig
    )


@router.post("", status_code=201, response_model=TransaccionOut)
def crear(datos: TransaccionIn, sesion: Ses, usuario: Usr):
    return servicio.crear(sesion, usuario, datos)


@router.patch("/{tx_id}", response_model=TransaccionOut)
def editar(tx_id: UUID, datos: TransaccionPatch, sesion: Ses, usuario: Usr):
    return servicio.editar(sesion, usuario, tx_id, datos)


@router.post("/{tx_id}/sugerencia/aceptar", response_model=TransaccionOut)
def aceptar_sugerencia(sesion: Ses, usuario: Usr, tx_id: UUID,
                       datos: AceptarSugerenciaIn = _SUGERENCIA_POR_DEFECTO):
    """Convierte la sugerencia en corrección manual (con `recordar`, crea la regla exacta)."""
    return clasificacion.aceptar_sugerencia(sesion, usuario, tx_id, datos.recordar)


@router.delete("/{tx_id}", status_code=204)
def anular(tx_id: UUID, sesion: Ses, usuario: Usr):
    servicio.anular(sesion, usuario, tx_id)
    return Response(status_code=204)
