import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.comun import Pagina, limite_query
from app.db import obtener_sesion
from app.dependencias import obtener_usuario_actual
from app.errores import ErrorApi
from app.modelos import Importacion, Transaccion, Usuario
from app.modulos.clasificacion import servicio as clasificacion
from app.modulos.clasificacion.esquemas import EjecutarOut
from app.modulos.ia.saneador import sanear
from app.modulos.importacion import servicio
from app.modulos.importacion.esquemas import (
    CandidataOut,
    ConfirmarIn,
    FilaOut,
    FilaPatch,
    ImportacionOut,
    InspeccionOut,
    PerfilIn,
    PerfilOut,
    PerfilPut,
)

registro = logging.getLogger("gestor.importacion")
_SIN_CUERPO = ConfirmarIn()  # cuerpo opcional: sin cuerpo equivale a aceptar_errores=false
perfiles = APIRouter(prefix="/perfiles-csv", tags=["perfiles-csv"])
importaciones = APIRouter(prefix="/importaciones", tags=["importaciones"])
Ses = Annotated[Session, Depends(obtener_sesion, scope="function")]
Usr = Annotated[UUID, Depends(obtener_usuario_actual)]


def _leer_archivo(request: Request, archivo: UploadFile) -> bytes:
    """Lee en memoria con tope; el archivo no se guarda y su nombre no se usa."""
    maximo = request.app.state.config.archivo_max_bytes
    contenido = archivo.file.read(maximo + 1)
    if len(contenido) > maximo:
        raise ErrorApi(413, "archivo_demasiado_grande", "El archivo supera el límite de 5 MB")
    return contenido


def _salida(sesion: Session, imp: Importacion) -> ImportacionOut:
    out = ImportacionOut.model_validate(imp)
    out.posibles_duplicadas = servicio.posibles_duplicadas(sesion, imp)
    return out


@perfiles.get("", response_model=Pagina[PerfilOut])
def listar_perfiles(sesion: Ses, usuario: Usr, limite: Annotated[int, Depends(limite_query)],
                    cursor: str | None = None, solo_activos: bool = True):
    items, sig = servicio.listar_perfiles(sesion, usuario, limite, cursor, solo_activos)
    return Pagina[PerfilOut](items=[PerfilOut.model_validate(i) for i in items], siguiente=sig)


@perfiles.post("", status_code=201, response_model=PerfilOut)
def crear_perfil(datos: PerfilIn, sesion: Ses, usuario: Usr):
    return servicio.crear_perfil(sesion, usuario, datos.nombre, datos.configuracion)


@perfiles.post("/inspeccionar", response_model=InspeccionOut)
def inspeccionar(
    request: Request, archivo: Annotated[UploadFile, File()],
    codificacion: Annotated[str, Form()] = "utf-8-sig", delimitador: Annotated[str, Form()] = ",",
    comillas: Annotated[str, Form()] = '"', filas_omitir: Annotated[int, Form(ge=0, le=1000)] = 0,
    tiene_encabezado: Annotated[bool, Form()] = True,
):
    if codificacion not in ("utf-8-sig", "cp1252", "latin-1") or len(delimitador) != 1 \
            or len(comillas) != 1:
        raise ErrorApi(422, "validacion", "Parámetros de lectura inválidos")
    return servicio.inspeccionar(_leer_archivo(request, archivo), codificacion, delimitador,
                                 comillas, filas_omitir, tiene_encabezado)


@perfiles.put("/{perfil_id}", response_model=PerfilOut)
def nueva_version(perfil_id: UUID, datos: PerfilPut, sesion: Ses, usuario: Usr):
    return servicio.nueva_version(sesion, usuario, perfil_id, datos.configuracion)


@importaciones.post("", status_code=201, response_model=ImportacionOut)
def crear(
    request: Request, sesion: Ses, usuario: Usr, cuenta_id: Annotated[UUID, Form()],
    perfil_id: Annotated[UUID, Form()], archivo: Annotated[UploadFile, File()],
):
    imp = servicio.crear_previa(sesion, request.app.state.config, usuario, cuenta_id, perfil_id,
                                _leer_archivo(request, archivo))
    return _salida(sesion, imp)


@importaciones.get("/{imp_id}", response_model=ImportacionOut)
def obtener(imp_id: UUID, sesion: Ses, usuario: Usr):
    return _salida(sesion, servicio.obtener_importacion(sesion, usuario, imp_id))


@importaciones.get("/{imp_id}/filas", response_model=Pagina[FilaOut])
def filas(request: Request, imp_id: UUID, sesion: Ses, usuario: Usr,
          limite: Annotated[int, Depends(limite_query)], cursor: str | None = None,
          estado: str | None = None):
    items, sig = servicio.listar_filas(sesion, usuario, imp_id, limite, cursor, estado)
    ids = {i.transaccion_candidata_id for i in items if i.transaccion_candidata_id}
    candidatas = {}
    if ids:  # siempre filtrado por usuario
        candidatas = {
            t.id: t for t in sesion.scalars(
                select(Transaccion).where(
                    Transaccion.usuario_id == usuario, Transaccion.id.in_(ids),
                    Transaccion.anulada_en.is_(None),  # una candidata anulada ya no se ofrece
                )
            )
        }
    ia = request.app.state.ia
    palabras = list(sesion.scalar(select(Usuario.palabras_ocultar).where(Usuario.id == usuario))
                    or []) if ia.habilitada else []
    salida = []
    for i in items:
        fila = FilaOut.model_validate(i)
        if ia.habilitada and i.estado != "error" and i.tipo in ("gasto", "ingreso") \
                and i.accion in (None, "importar"):
            fila.texto_ia = sanear(i.descripcion or "", palabras)
        c = candidatas.get(i.transaccion_candidata_id)
        fila.candidata = CandidataOut.model_validate(c) if c else None
        salida.append(fila)
    return Pagina[FilaOut](items=salida, siguiente=sig)


@importaciones.patch("/{imp_id}/filas/{numero}", response_model=FilaOut)
def editar_fila(imp_id: UUID, numero: int, datos: FilaPatch, sesion: Ses, usuario: Usr):
    return servicio.editar_fila(sesion, usuario, imp_id, numero, datos.accion, datos.enviar_ia,
                                datos.tipo)


@importaciones.post("/{imp_id}/confirmar", response_model=ImportacionOut)
def confirmar(imp_id: UUID, request: Request, respuesta: Response, usuario: Usr,
              datos: ConfirmarIn = _SIN_CUERPO):
    """Confirma en una transacción; DESPUÉS del commit aplica reglas y, si está habilitada, la IA
    (sin transacción abierta durante la llamada). Un fallo al clasificar no deshace la importación."""
    estado = request.app.state
    colector: dict = {}
    with estado.fabrica.begin() as sesion:
        salida = _salida(sesion, servicio.confirmar(sesion, usuario, imp_id, datos.aceptar_errores,
                                                    colector))
    if colector.get("ids"):
        try:
            # Sin lista aprobada, la aprobación es vacía: nada sale y se cuentan los textos omitidos.
            aprobacion = clasificacion.Aprobacion(
                frozenset((t.naturaleza, t.texto) for t in datos.textos_ia or []),
                frozenset((c.naturaleza, c.nombre) for c in datos.categorias_ia or []))
            resultado = EjecutarOut(**clasificacion.ejecutar(
                estado.fabrica, estado.ia, usuario, colector["ids"], usar_ia=estado.ia.habilitada,
                aprobacion=aprobacion, ids_ia=colector["ids_ia"]))
            # Cabecera y no campo del cuerpo: repetir confirmar (o confirmar a la vez) debe devolver
            # exactamente el mismo cuerpo, y solo la llamada que importó clasifica.
            respuesta.headers["X-Clasificacion"] = resultado.model_dump_json()
        except Exception as e:
            registro.warning("no se pudo clasificar lo importado (%s)", type(e).__name__)
    return salida


@importaciones.delete("/{imp_id}", response_model=ImportacionOut)
def descartar(imp_id: UUID, sesion: Ses, usuario: Usr):
    return _salida(sesion, servicio.descartar(sesion, usuario, imp_id))
