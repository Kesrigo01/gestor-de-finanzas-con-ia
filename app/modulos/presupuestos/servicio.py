from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.comun import paginar
from app.errores import ErrorApi
from app.modelos import Presupuesto
from app.modulos.categorias import servicio as categorias


def listar(sesion: Session, usuario_id: UUID, mes: date, limite: int, cursor: str | None):
    q = select(Presupuesto).where(Presupuesto.usuario_id == usuario_id, Presupuesto.mes == mes)
    return paginar(sesion, q, Presupuesto.categoria_id, Presupuesto.id, limite, cursor)


def guardar(sesion: Session, usuario_id: UUID, categoria_id: UUID, mes: date, importe) -> Presupuesto:
    cat = categorias.obtener(sesion, usuario_id, categoria_id)
    if cat.naturaleza != "gasto":
        raise ErrorApi(422, "categoria_no_aplica", "Solo las categorías de gasto tienen presupuesto")
    if importe < 0:
        raise ErrorApi(422, "importe_negativo", "El presupuesto no puede ser negativo")
    sesion.execute(
        insert(Presupuesto)
        .values(usuario_id=usuario_id, categoria_id=categoria_id, mes=mes, importe=importe)
        .on_conflict_do_update(
            index_elements=["usuario_id", "categoria_id", "mes"], set_={"importe": importe}
        )
    )
    return sesion.scalar(
        select(Presupuesto).where(
            Presupuesto.usuario_id == usuario_id, Presupuesto.categoria_id == categoria_id,
            Presupuesto.mes == mes,
        ).execution_options(populate_existing=True)
    )
