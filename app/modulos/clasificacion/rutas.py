from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.comun import Pagina, limite_query, paginar
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.modelos import Regla
from app.modulos.clasificacion import servicio
from app.modulos.clasificacion.esquemas import (
    CategoriasEnvioOut,
    EjecutarIn,
    EjecutarOut,
    PreviaIn,
    PreviaOut,
    PrivacidadIO,
    ReglaIn,
    ReglaOut,
    ReglaPatch,
)

reglas = APIRouter(prefix="/reglas", tags=["reglas"])
clasificacion = APIRouter(prefix="/clasificacion", tags=["clasificacion"])
ajustes = APIRouter(prefix="/ajustes", tags=["ajustes"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


@reglas.get("", response_model=Pagina[ReglaOut])
def listar(sesion: Ses, usuario: Usr, limite: Annotated[int, Depends(limite_query)],
           cursor: str | None = None):
    q = select(Regla).where(Regla.usuario_id == usuario)
    items, sig = paginar(sesion, q, Regla.creado_en, Regla.id, limite, cursor, descendente=True)
    return Pagina[ReglaOut](items=[ReglaOut.model_validate(i) for i in items], siguiente=sig)


@reglas.post("", status_code=201, response_model=ReglaOut)
def crear(datos: ReglaIn, sesion: Ses, usuario: Usr):
    regla, aplicadas = servicio.crear_regla(sesion, usuario, datos)
    salida = ReglaOut.model_validate(regla)
    salida.aplicadas = aplicadas
    return salida


@reglas.patch("/{regla_id}", response_model=ReglaOut)
def editar(regla_id: UUID, datos: ReglaPatch, sesion: Ses, usuario: Usr):
    return servicio.editar_regla(sesion, usuario, regla_id, datos)


@reglas.delete("/{regla_id}", status_code=204)
def borrar(regla_id: UUID, sesion: Ses, usuario: Usr):
    servicio.borrar_regla(sesion, usuario, regla_id)
    return Response(status_code=204)


# Las rutas siguientes NO usan la sesión por petición: la llamada a la IA no puede ocurrir con una
# transacción abierta. El servicio abre transacciones cortas propias desde la fábrica.


@clasificacion.post("/previa", response_model=PreviaOut)
def previa(datos: PreviaIn, request: Request, usuario: Usr):
    e = request.app.state
    return servicio.previa(e.fabrica, e.ia, usuario, datos.ids, datos.reclasificar)


@clasificacion.post("/ejecutar", response_model=EjecutarOut)
def ejecutar(datos: EjecutarIn, request: Request, usuario: Usr):
    e = request.app.state
    aprobacion = None
    if datos.usar_ia:  # el modelo ya garantiza que ambas listas vienen (vacías = no enviar)
        aprobacion = servicio.Aprobacion(
            frozenset((t.naturaleza, t.texto) for t in datos.textos),
            frozenset((c.naturaleza, c.nombre) for c in datos.categorias))
    return servicio.ejecutar(e.fabrica, e.ia, usuario, datos.ids, usar_ia=datos.usar_ia,
                             reclasificar=datos.reclasificar, aprobacion=aprobacion)


@clasificacion.get("/categorias-envio", response_model=CategoriasEnvioOut)
def categorias_envio(request: Request, usuario: Usr):
    """Nombres de categoría que saldrían hacia la IA (la previa de importación los muestra)."""
    return servicio.categorias_envio(request.app.state.fabrica, usuario)


@ajustes.get("/privacidad", response_model=PrivacidadIO)
def leer_privacidad(sesion: Ses, usuario: Usr):
    return PrivacidadIO(palabras_ocultar=servicio.obtener_privacidad(sesion, usuario))


@ajustes.put("/privacidad", response_model=PrivacidadIO)
def guardar_privacidad(datos: PrivacidadIO, sesion: Ses, usuario: Usr):
    """Palabras que nunca salen hacia la IA (se borran de los textos y excluyen categorías)."""
    return PrivacidadIO(palabras_ocultar=servicio.guardar_privacidad(
        sesion, usuario, datos.palabras_ocultar))
