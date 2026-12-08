from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.comun import paginar
from app.errores import ErrorApi, no_encontrado
from app.modelos import Categoria
from app.modulos.categorias.esquemas import CategoriaIn, CategoriaPatch


def obtener(sesion: Session, usuario_id: UUID, categoria_id: UUID) -> Categoria:
    c = sesion.scalar(
        select(Categoria).where(Categoria.usuario_id == usuario_id, Categoria.id == categoria_id)
    )
    if c is None:
        raise no_encontrado("Categoría")
    return c


def listar(sesion: Session, usuario_id: UUID, limite: int, cursor: str | None):
    q = select(Categoria).where(Categoria.usuario_id == usuario_id)
    return paginar(sesion, q, Categoria.nombre, Categoria.id, limite, cursor)


def _guardar(sesion: Session) -> None:
    try:
        sesion.flush()
    except IntegrityError as e:
        raise ErrorApi(409, "nombre_duplicado", "Ya existe una categoría con ese nombre") from e


def crear(sesion: Session, usuario_id: UUID, datos: CategoriaIn) -> Categoria:
    c = Categoria(usuario_id=usuario_id, **datos.model_dump())
    sesion.add(c)
    _guardar(sesion)
    return c


def editar(sesion: Session, usuario_id: UUID, categoria_id: UUID, datos: CategoriaPatch):
    c = obtener(sesion, usuario_id, categoria_id)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        if valor is None:
            raise ErrorApi(422, "validacion", "Valor nulo no permitido")
        setattr(c, campo, valor)
    _guardar(sesion)
    return c
