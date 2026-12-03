from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.comun import paginar
from app.errores import ErrorApi, no_encontrado
from app.modelos import Categoria, Cuenta, Transaccion
from app.modulos.clasificacion import servicio as clasificacion
from app.modulos.movimientos.esquemas import TransaccionIn, TransaccionPatch
from app.texto import comercio_normalizado

CONF_MANUAL = Decimal("1.000")


def _escapar_like(t: str) -> str:
    return t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def listar(
    sesion: Session, usuario_id: UUID, limite: int, cursor: str | None, *,
    desde: date | None, hasta: date | None, cuenta_id: UUID | None, categoria_id: UUID | None,
    tipo: str | None, texto: str | None, sin_categoria: bool,
    incluir_anuladas: bool, con_sugerencia: bool = False,
):
    q = select(Transaccion).where(Transaccion.usuario_id == usuario_id)
    if not incluir_anuladas:
        q = q.where(Transaccion.anulada_en.is_(None))
    if desde:
        q = q.where(Transaccion.fecha >= desde)
    if hasta:
        q = q.where(Transaccion.fecha <= hasta)
    if cuenta_id:
        q = q.where(Transaccion.cuenta_id == cuenta_id)
    if categoria_id:
        q = q.where(Transaccion.categoria_id == categoria_id)
    if tipo:
        q = q.where(Transaccion.tipo == tipo)
    if texto:
        q = q.where(Transaccion.descripcion.ilike(f"%{_escapar_like(texto)}%", escape="\\"))
    if sin_categoria:
        q = q.where(Transaccion.categoria_id.is_(None))
    if con_sugerencia:
        q = q.where(Transaccion.categoria_sugerida_id.is_not(None), Transaccion.categoria_id.is_(None))
    return paginar(sesion, q, Transaccion.fecha, Transaccion.id, limite, cursor, descendente=True)


def _validar_categoria(sesion: Session, usuario_id: UUID, categoria_id: UUID, tipo: str) -> None:
    cat = sesion.scalar(
        select(Categoria).where(Categoria.usuario_id == usuario_id, Categoria.id == categoria_id)
    )
    if cat is None:
        raise no_encontrado("Categoría")
    if tipo == "transferencia" or cat.naturaleza != tipo:
        raise ErrorApi(422, "categoria_no_aplica", "La categoría no corresponde al tipo")
    if not cat.activa:
        raise ErrorApi(422, "categoria_inactiva", "La categoría está inactiva")


def crear(sesion: Session, usuario_id: UUID, datos: TransaccionIn) -> Transaccion:
    cuenta = sesion.scalar(
        select(Cuenta).where(Cuenta.usuario_id == usuario_id, Cuenta.id == datos.cuenta_id)
    )
    if cuenta is None:
        raise no_encontrado("Cuenta")
    if not cuenta.activa:
        raise ErrorApi(422, "cuenta_inactiva", "La cuenta está inactiva")
    if datos.importe == 0:
        raise ErrorApi(422, "importe_cero", "El importe no puede ser cero")
    tipo = datos.tipo or ("gasto" if datos.importe < 0 else "ingreso")
    if datos.categoria_id:
        _validar_categoria(sesion, usuario_id, datos.categoria_id, tipo)
    t = Transaccion(
        usuario_id=usuario_id, cuenta_id=datos.cuenta_id, categoria_id=datos.categoria_id,
        fecha=datos.fecha, importe=datos.importe, tipo=tipo, descripcion=datos.descripcion.strip(),
        comercio_normalizado=comercio_normalizado(datos.descripcion), origen="manual",
        origen_categoria="manual" if datos.categoria_id else "ninguno",
        confianza=CONF_MANUAL if datos.categoria_id else None,
    )
    sesion.add(t)
    sesion.flush()
    clasificacion.clasificar_al_crear(sesion, usuario_id, t)  # reglas al guardar; sin IA
    return t


def obtener(sesion: Session, usuario_id: UUID, tx_id: UUID, bloquear: bool = False) -> Transaccion:
    q = select(Transaccion).where(Transaccion.usuario_id == usuario_id, Transaccion.id == tx_id)
    t = sesion.scalar(q.with_for_update() if bloquear else q)
    if t is None:
        raise no_encontrado("Transacción")
    return t


def al_corregir_categoria(sesion: Session, usuario_id: UUID, t: Transaccion, recordar: bool) -> None:
    """Corrección manual (arquitectura §6): con `recordar`, crea o actualiza la regla exacta del
    comercio y la aplica a los pendientes sin categoría. Los futuros la usan al clasificarse."""
    if recordar:
        clasificacion.recordar_correccion(sesion, usuario_id, t)


def fijar_categoria(sesion: Session, usuario_id: UUID, t: Transaccion, categoria_id: UUID,
                    recordar: bool) -> None:
    """Convierte la categoría en corrección manual (usada al aceptar una sugerencia)."""
    _validar_categoria(sesion, usuario_id, categoria_id, t.tipo)
    t.categoria_id, t.origen_categoria, t.confianza, t.regla_id = (
        categoria_id, "manual", CONF_MANUAL, None)
    t.categoria_sugerida_id = t.confianza_sugerida = None
    al_corregir_categoria(sesion, usuario_id, t, recordar)
    sesion.flush()


def editar(sesion: Session, usuario_id: UUID, tx_id: UUID, datos: TransaccionPatch) -> Transaccion:
    if "categoria_id" in datos.model_fields_set:  # orden único de bloqueo (ver bloquear_usuario)
        clasificacion.bloquear_usuario(sesion, usuario_id)
    t = obtener(sesion, usuario_id, tx_id, bloquear=True)
    if t.anulada_en is not None:
        raise ErrorApi(409, "transaccion_anulada", "La transacción está anulada")
    cambios = datos.model_dump(exclude_unset=True)
    cambios.pop("recordar", None)
    for campo in ("fecha", "importe", "tipo", "descripcion"):
        if campo in cambios and cambios[campo] is None:
            raise ErrorApi(422, "validacion", "Valor nulo no permitido")
    if cambios.get("importe") == 0:
        raise ErrorApi(422, "importe_cero", "El importe no puede ser cero")
    nuevo_tipo = cambios.get("tipo", t.tipo)
    cambia_categoria = "categoria_id" in cambios
    categoria = cambios["categoria_id"] if cambia_categoria else t.categoria_id
    if categoria is not None and (cambia_categoria or nuevo_tipo != t.tipo):
        _validar_categoria(sesion, usuario_id, categoria, nuevo_tipo)
    for campo in ("fecha", "importe", "tipo", "descripcion"):
        if campo in cambios:
            setattr(t, campo, cambios[campo].strip() if campo == "descripcion" else cambios[campo])
    if "descripcion" in cambios:
        t.comercio_normalizado = comercio_normalizado(t.descripcion)
    if cambia_categoria:
        t.categoria_id = categoria
        t.origen_categoria = "manual" if categoria else "ninguno"
        t.confianza = CONF_MANUAL if categoria else None
        t.regla_id = None
        t.categoria_sugerida_id = None
        t.confianza_sugerida = None
        if categoria:
            al_corregir_categoria(sesion, usuario_id, t, datos.recordar)
    sesion.flush()
    return t


def anular(sesion: Session, usuario_id: UUID, tx_id: UUID) -> None:
    t = obtener(sesion, usuario_id, tx_id, bloquear=True)
    if t.anulada_en is None:
        t.anulada_en = func.now()
        sesion.flush()
