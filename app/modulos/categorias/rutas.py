from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.comun import Pagina, limite_query
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modulos.categorias import servicio
from app.modulos.categorias.esquemas import CategoriaIn, CategoriaOut, CategoriaPatch

router = APIRouter(prefix="/categorias", tags=["categorias"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


@router.get("", response_model=Pagina[CategoriaOut])
def listar(sesion: Ses, usuario: Usr, limite: Annotated[int, Depends(limite_query)],
           cursor: str | None = None):
    items, sig = servicio.listar(sesion, usuario, limite, cursor)
    return Pagina[CategoriaOut](items=[CategoriaOut.model_validate(i) for i in items],
                                siguiente=sig)


@router.post("", status_code=201, response_model=CategoriaOut)
def crear(datos: CategoriaIn, sesion: Ses, usuario: Usr):
    return servicio.crear(sesion, usuario, datos)


@router.patch("/{categoria_id}", response_model=CategoriaOut)
def editar(categoria_id: UUID, datos: CategoriaPatch, sesion: Ses, usuario: Usr):
    return servicio.editar(sesion, usuario, categoria_id, datos)
