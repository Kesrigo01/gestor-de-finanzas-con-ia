from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.comun import paginar
from app.errores import ErrorApi, no_encontrado
from app.modelos import Cuenta
from app.modulos.cuentas.esquemas import CuentaIn, CuentaPatch


def obtener(sesion: Session, usuario_id: UUID, cuenta_id: UUID) -> Cuenta:
    c = sesion.scalar(select(Cuenta).where(Cuenta.usuario_id == usuario_id, Cuenta.id == cuenta_id))
    if c is None:
        raise no_encontrado("Cuenta")
    return c


def listar(sesion: Session, usuario_id: UUID, limite: int, cursor: str | None):
    q = select(Cuenta).where(Cuenta.usuario_id == usuario_id)
    return paginar(sesion, q, Cuenta.nombre, Cuenta.id, limite, cursor)


def _guardar(sesion: Session) -> None:
    try:
        sesion.flush()
    except IntegrityError as e:
        raise ErrorApi(409, "nombre_duplicado", "Ya existe una cuenta con ese nombre") from e


def crear(sesion: Session, usuario_id: UUID, datos: CuentaIn) -> Cuenta:
    c = Cuenta(usuario_id=usuario_id, **datos.model_dump())
    sesion.add(c)
    _guardar(sesion)
    return c


def editar(sesion: Session, usuario_id: UUID, cuenta_id: UUID, datos: CuentaPatch) -> Cuenta:
    c = obtener(sesion, usuario_id, cuenta_id)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        if valor is None:
            raise ErrorApi(422, "validacion", "Valor nulo no permitido")
        setattr(c, campo, valor)
    _guardar(sesion)
    return c
