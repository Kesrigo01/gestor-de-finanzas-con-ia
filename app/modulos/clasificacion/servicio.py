"""Clasificación (arquitectura §6): reglas, correcciones, sugerencias e integración con la IA.

Precedencia: 1) categoría manual (nunca se sobrescribe); 2) regla activa de la misma naturaleza;
3) respuesta guardada de la IA; 4) IA, en lotes de hasta 20 textos distintos; 5) sin categoría.
La llamada a la IA se hace SIN transacción abierta: `ejecutar` usa transacciones cortas propias.
"""

import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.errores import ErrorApi, no_encontrado
from app.modelos import Categoria, Regla, Transaccion, Usuario
from app.modulos.clasificacion.esquemas import ReglaIn, ReglaPatch
from app.modulos.ia import prompts
from app.modulos.ia.saneador import contiene_dato_sensible, sanear
from app.modulos.ia.servicio import ServicioIA
from app.modulos.ia.validador import CONFIANZA, ESQUEMA_CLASIFICACION, validar_clasificacion
from app.texto import comercio_normalizado

registro = logging.getLogger("gestor.clasificacion")

CONF_REGLA = {"exacto": Decimal("1.000"), "prefijo": Decimal("0.950"), "contiene": Decimal("0.900")}
ORDEN_PATRON = {"exacto": 0, "prefijo": 1, "contiene": 2}
UMBRAL_ASIGNAR = Decimal("0.700")
LOTE = 20
MIN_LOTE_S = 1.0  # sin al menos esto de plazo de la operación, no se envía otro lote
PROPOSITO = "clasificacion"

# ------------------------------------------------------------------------------------------- reglas


def _orden(r: Regla) -> tuple:
    """`correccion` antes que `usuario`; exacto, prefijo, contiene; prioridad menor; patrón más
    largo; ID."""
    return (0 if r.origen == "correccion" else 1, ORDEN_PATRON[r.tipo_patron], r.prioridad,
            -len(r.patron), str(r.id))


def _coincide(r: Regla, comercio: str) -> bool:
    if r.tipo_patron == "exacto":
        return comercio == r.patron
    if r.tipo_patron == "prefijo":
        return comercio.startswith(r.patron)
    return r.patron in comercio


def bloquear_usuario(s: Session, usuario_id: UUID) -> None:
    """Orden único de bloqueo: todo lo que escribe clasificación (correcciones, reglas, aplicación
    de la IA) toma primero este bloqueo por usuario y solo después las filas de movimientos. Sin
    él, dos transacciones que bloquean los mismos movimientos en distinto orden se interbloquean."""
    s.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
              {"k": f"clasificacion:{usuario_id}"})


def elegir_regla(reglas: list[Regla], comercio: str) -> Regla | None:
    """`reglas` ya filtradas por naturaleza y activas; devuelve la de mayor precedencia."""
    if not comercio:
        return None
    return min((r for r in reglas if _coincide(r, comercio)), key=_orden, default=None)


def reglas_activas(s: Session, usuario_id: UUID) -> dict[str, list[Regla]]:
    q = select(Regla).join(
        Categoria, (Categoria.usuario_id == Regla.usuario_id) & (Categoria.id == Regla.categoria_id)
    ).where(Regla.usuario_id == usuario_id, Regla.activa.is_(True), Categoria.activa.is_(True))
    por_nat: dict[str, list[Regla]] = defaultdict(list)
    for r in s.scalars(q):
        por_nat[r.naturaleza].append(r)
    return por_nat


def elegible(t: Transaccion, reclasificar: bool) -> bool:
    if t.anulada_en is not None or t.tipo not in ("gasto", "ingreso"):
        return False
    if t.origen_categoria == "manual":
        return False  # una categoría manual nunca se sobrescribe
    if t.categoria_id is None:
        return True
    return reclasificar and t.origen_categoria in ("regla", "ia")


def _asignar_regla(t: Transaccion, r: Regla) -> None:
    t.categoria_id, t.origen_categoria, t.confianza = r.categoria_id, "regla", CONF_REGLA[r.tipo_patron]
    t.regla_id, t.categoria_sugerida_id, t.confianza_sugerida = r.id, None, None


def _asignar_ia(t: Transaccion, categoria_id: UUID | None, conf: Decimal) -> str | None:
    """Con 0.700 o más se asigna; con menos queda como sugerencia. Devuelve 'asignada',
    'sugerida' o None (sin cambios)."""
    if categoria_id is None:
        return None
    if conf >= UMBRAL_ASIGNAR:
        t.categoria_id, t.origen_categoria, t.confianza = categoria_id, "ia", conf
        t.regla_id, t.categoria_sugerida_id, t.confianza_sugerida = None, None, None
        return "asignada"
    if t.categoria_id is None:  # un movimiento ya clasificado no se degrada a sugerencia
        t.categoria_sugerida_id, t.confianza_sugerida = categoria_id, conf
        return "sugerida"
    return None


def aplicar_reglas(s: Session, usuario_id: UUID, txs: list[Transaccion],
                   reclasificar: bool = False) -> int:
    """Solo reglas, sin IA. Devuelve cuántos movimientos clasificó."""
    reglas = reglas_activas(s, usuario_id)
    n = 0
    for t in txs:
        if elegible(t, reclasificar) and (r := elegir_regla(reglas.get(t.tipo, []), t.comercio_normalizado)):
            _asignar_regla(t, r)
            n += 1
    s.flush()
    return n


def clasificar_al_crear(s: Session, usuario_id: UUID, t: Transaccion) -> None:
    """Movimiento manual sin categoría: reglas al guardar; un fallo no impide guardarlo."""
    if t.categoria_id is not None:
        return
    try:
        with s.begin_nested():
            aplicar_reglas(s, usuario_id, [t])
    except Exception as e:
        registro.warning("no se pudo clasificar el movimiento nuevo (%s)", type(e).__name__)


def _pendientes(s: Session, usuario_id: UUID, naturaleza: str) -> list[Transaccion]:
    return list(s.scalars(select(Transaccion).where(
        Transaccion.usuario_id == usuario_id, Transaccion.tipo == naturaleza,
        Transaccion.categoria_id.is_(None), Transaccion.anulada_en.is_(None)
    ).order_by(Transaccion.id).with_for_update()))


def aplicar_a_pendientes(s: Session, usuario_id: UUID, naturaleza: str) -> int:
    return aplicar_reglas(s, usuario_id, _pendientes(s, usuario_id, naturaleza))


def recordar_correccion(s: Session, usuario_id: UUID, t: Transaccion) -> None:
    """Crea o actualiza la regla exacta de `comercio_normalizado` y la aplica a los pendientes."""
    if not t.comercio_normalizado or t.categoria_id is None or t.tipo not in ("gasto", "ingreso"):
        return
    s.execute(pg_insert(Regla).values(
        usuario_id=usuario_id, categoria_id=t.categoria_id, naturaleza=t.tipo, tipo_patron="exacto",
        patron=t.comercio_normalizado, prioridad=100, origen="correccion", activa=True,
    ).on_conflict_do_update(
        index_elements=["usuario_id", "naturaleza", "tipo_patron", "patron"],
        set_={"categoria_id": t.categoria_id, "origen": "correccion", "activa": True,
              "actualizado_en": func.now()},
    ))
    aplicar_a_pendientes(s, usuario_id, t.tipo)


def aceptar_sugerencia(s: Session, usuario_id: UUID, tx_id: UUID, recordar: bool) -> Transaccion:
    from app.modulos.movimientos import servicio as movimientos  # evita ciclo de importación

    bloquear_usuario(s, usuario_id)
    t = movimientos.obtener(s, usuario_id, tx_id, bloquear=True)
    if t.anulada_en is not None:
        raise ErrorApi(409, "transaccion_anulada", "La transacción está anulada")
    if t.categoria_sugerida_id is None:
        raise ErrorApi(409, "sin_sugerencia", "El movimiento no tiene una sugerencia")
    movimientos.fijar_categoria(s, usuario_id, t, t.categoria_sugerida_id, recordar)
    return t


# ---------------------------------------------------------------------------------- API de reglas


def _categoria(s: Session, usuario_id: UUID, categoria_id: UUID) -> Categoria:
    c = s.scalar(select(Categoria).where(Categoria.usuario_id == usuario_id,
                                         Categoria.id == categoria_id))
    if c is None:
        raise no_encontrado("Categoría")
    if not c.activa:
        raise ErrorApi(422, "categoria_inactiva", "La categoría está inactiva")
    return c


def _patron(texto: str) -> str:
    p = comercio_normalizado(texto)
    if not p:
        raise ErrorApi(422, "patron_invalido", "El patrón no contiene letras utilizables")
    return p


def obtener_regla(s: Session, usuario_id: UUID, regla_id: UUID) -> Regla:
    r = s.scalar(select(Regla).where(Regla.usuario_id == usuario_id, Regla.id == regla_id)
                 .with_for_update())
    if r is None:
        raise no_encontrado("Regla")
    return r


def crear_regla(s: Session, usuario_id: UUID, d: ReglaIn) -> tuple[Regla, int]:
    bloquear_usuario(s, usuario_id)
    cat = _categoria(s, usuario_id, d.categoria_id)
    r = Regla(usuario_id=usuario_id, categoria_id=cat.id, naturaleza=cat.naturaleza,
              tipo_patron=d.tipo_patron, patron=_patron(d.patron), prioridad=d.prioridad,
              origen="usuario", activa=True)
    s.add(r)
    try:
        s.flush()
    except IntegrityError as e:
        raise ErrorApi(409, "regla_duplicada", "Ya existe una regla con ese patrón") from e
    aplicadas = aplicar_a_pendientes(s, usuario_id, cat.naturaleza) if d.aplicar_pendientes else 0
    return r, aplicadas


def editar_regla(s: Session, usuario_id: UUID, regla_id: UUID, d: ReglaPatch) -> Regla:
    bloquear_usuario(s, usuario_id)
    r = obtener_regla(s, usuario_id, regla_id)
    cambios = d.model_dump(exclude_unset=True)
    if any(cambios.get(k) is None for k in cambios):
        raise ErrorApi(422, "validacion", "Valor nulo no permitido")
    if "categoria_id" in cambios:
        cat = _categoria(s, usuario_id, cambios["categoria_id"])
        r.categoria_id, r.naturaleza = cat.id, cat.naturaleza
    if "patron" in cambios:
        r.patron = _patron(cambios["patron"])
    for campo in ("tipo_patron", "prioridad", "activa"):
        if campo in cambios:
            setattr(r, campo, cambios[campo])
    try:
        s.flush()
    except IntegrityError as e:
        raise ErrorApi(409, "regla_duplicada", "Ya existe una regla con ese patrón") from e
    return r


def borrar_regla(s: Session, usuario_id: UUID, regla_id: UUID) -> None:
    """Los movimientos que la usaron conservan su categoría; solo pierden el vínculo."""
    bloquear_usuario(s, usuario_id)
    r = obtener_regla(s, usuario_id, regla_id)
    s.execute(update(Transaccion).where(Transaccion.usuario_id == usuario_id,
                                        Transaccion.regla_id == r.id).values(regla_id=None))
    s.execute(delete(Regla).where(Regla.id == r.id))


# ---------------------------------------------------------------------- plan: previa y ejecución


@dataclass(frozen=True)
class Aprobacion:
    """Lo que el usuario vio en la previa y aprobó. Fuera de esto, nada sale hacia la IA."""

    textos: frozenset[tuple[str, str]] = frozenset()  # (naturaleza, texto saneado)
    categorias: frozenset[tuple[str, str]] = frozenset()  # (naturaleza, nombre)


@dataclass
class Grupo:
    naturaleza: str
    texto: str
    clave: str
    ids: list[UUID] = field(default_factory=list)


@dataclass
class Plan:
    por_regla: list[tuple[UUID, Regla]] = field(default_factory=list)
    por_cache: list[tuple[UUID, UUID, str]] = field(default_factory=list)  # (tx, categoria, confianza)
    grupos: list[Grupo] = field(default_factory=list)
    sin_envio: int = 0
    omitidos: int = 0  # textos que necesitaban la IA y no fueron aprobados (o ya no coinciden)
    categorias: dict[str, dict[str, UUID]] = field(default_factory=dict)  # naturaleza -> nombre -> id
    categorias_omitidas: int = 0  # excluidas por contener datos sensibles


def _palabras(s: Session, usuario_id: UUID) -> list[str]:
    return list(s.scalar(select(Usuario.palabras_ocultar).where(Usuario.id == usuario_id)) or [])


def _categorias_enviables(s: Session, usuario_id: UUID, palabras: list[str]
                          ) -> tuple[dict[str, dict[str, UUID]], int]:
    """Categorías activas que pueden salir: sin palabra oculta, correo, URL ni 4+ dígitos.
    Devuelve también cuántas se excluyeron por datos sensibles."""
    res: dict[str, dict[str, UUID]] = defaultdict(dict)
    omitidas = 0
    for c in s.scalars(select(Categoria).where(Categoria.usuario_id == usuario_id,
                                               Categoria.activa.is_(True)).order_by(Categoria.nombre)):
        if contiene_dato_sensible(c.nombre, palabras):
            omitidas += 1
        else:
            res[c.naturaleza][c.nombre] = c.id
    return res, omitidas


def _cargar(s: Session, usuario_id: UUID, ids: list[UUID], reclasificar: bool,
            bloquear: bool) -> list[Transaccion]:
    q = select(Transaccion).where(Transaccion.usuario_id == usuario_id, Transaccion.id.in_(ids)
                                  ).order_by(Transaccion.id)
    txs = s.scalars(q.with_for_update() if bloquear else q)
    return [t for t in txs if elegible(t, reclasificar)]


def clave_item(ia: ServicioIA, texto: str, naturaleza: str, nombres: list[str]) -> str:
    return ia.clave_cache(PROPOSITO, prompts.VERSION_CLASIFICACION, ESQUEMA_CLASIFICACION,
                          {"texto": texto, "naturaleza": naturaleza, "categorias": sorted(nombres)})


def planificar(s: Session, ia: ServicioIA, usuario_id: UUID, txs: list[Transaccion], *,
               usar_ia: bool, aprobacion: Aprobacion | None = None,
               ids_ia: set[UUID] | None = None) -> Plan:
    """Solo lee. Aplica la precedencia §6 sin modificar nada. Con `aprobacion`, solo se arman
    grupos para textos aprobados; sin ella (la previa) se arman todos los enviables."""
    palabras = _palabras(s, usuario_id)
    cats, omitidas = _categorias_enviables(s, usuario_id, palabras)
    plan = Plan(categorias=cats, categorias_omitidas=omitidas)
    reglas = reglas_activas(s, usuario_id)
    grupos: dict[tuple[str, str], Grupo] = {}
    for t in txs:
        regla = elegir_regla(reglas.get(t.tipo, []), t.comercio_normalizado)
        if regla is not None:
            plan.por_regla.append((t.id, regla))
            continue
        if not usar_ia or (ids_ia is not None and t.id not in ids_ia):
            continue
        texto = sanear(t.descripcion, palabras)
        if texto is None:
            plan.sin_envio += 1
            continue
        nombres = plan.categorias.get(t.tipo, {})
        if not nombres:
            continue
        g = grupos.setdefault((t.tipo, texto), Grupo(
            t.tipo, texto, clave_item(ia, texto, t.tipo, list(nombres))))
        g.ids.append(t.id)
    for g in sorted(grupos.values(), key=lambda g: (g.naturaleza, g.texto)):
        guardada = ia.buscar_cache(s, usuario_id, g.clave)
        cat = plan.categorias.get(g.naturaleza, {}).get((guardada or {}).get("categoria") or "")
        if guardada is not None and ((guardada.get("categoria") is None) or cat is not None):
            for tid in g.ids:  # acierto de caché: costo cero (también cuando la IA dijo «ninguna»)
                if cat is not None:
                    plan.por_cache.append((tid, cat, guardada["confianza"]))
        elif aprobacion is not None and not (
                (g.naturaleza, g.texto) in aprobacion.textos
                and all((g.naturaleza, n) in aprobacion.categorias for n in plan.categorias[g.naturaleza])):
            # Se envía solo si el texto Y toda la lista de categorías que acompañaría fueron aprobados.
            plan.omitidos += 1
        else:
            plan.grupos.append(g)
    return plan


def _lotes(grupos: list[Grupo]) -> list[list[Grupo]]:
    res: list[list[Grupo]] = []
    por_nat: dict[str, list[Grupo]] = defaultdict(list)
    for g in grupos:
        por_nat[g.naturaleza].append(g)
    for lista in por_nat.values():
        res.extend(lista[i:i + LOTE] for i in range(0, len(lista), LOTE))
    return res


def categorias_envio(fabrica: sessionmaker[Session], usuario_id: UUID) -> dict:
    """Nombres de categoría que podrían salir hacia la IA (para mostrarlos en la importación)."""
    with fabrica.begin() as s:
        cats, omitidas = _categorias_enviables(s, usuario_id, _palabras(s, usuario_id))
    return {"categorias": [{"naturaleza": n, "nombre": nombre}
                           for n in sorted(cats) for nombre in cats[n]],
            "categorias_omitidas": omitidas}


def previa(fabrica: sessionmaker[Session], ia: ServicioIA, usuario_id: UUID, ids: list[UUID],
           reclasificar: bool) -> dict:
    """TODO lo variable que `ejecutar` enviaría: textos saneados y nombres de categoría. No escribe
    ni llama a la IA."""
    vacia = {"items": [], "categorias": [], "categorias_omitidas": 0, "lotes": 0, "sin_envio": 0}
    with fabrica.begin() as s:
        estado = ia.consumo(s)["estado"]
        txs = _cargar(s, usuario_id, ids, reclasificar, bloquear=False)
        if estado in ("deshabilitada", "tope_agotado", "bloqueada"):
            plan = planificar(s, ia, usuario_id, txs, usar_ia=False)
            return {**vacia, "ia_estado": estado, "resueltos_sin_ia": len(plan.por_regla)}
        plan = planificar(s, ia, usuario_id, txs, usar_ia=True)
    con_items = sorted({g.naturaleza for g in plan.grupos})
    return {
        "ia_estado": None,
        "items": [{"texto": g.texto, "naturaleza": g.naturaleza, "movimientos": len(g.ids)}
                  for g in plan.grupos],
        "categorias": [{"naturaleza": n, "nombre": nombre}
                       for n in con_items for nombre in plan.categorias.get(n, {})],
        "categorias_omitidas": plan.categorias_omitidas,
        "lotes": len(_lotes(plan.grupos)),
        "sin_envio": plan.sin_envio,
        "resueltos_sin_ia": len(plan.por_regla) + len(plan.por_cache),
    }


def _aplicar_grupo(s: Session, usuario_id: UUID, g: Grupo, cat_id: UUID | None, confianza: str,
                   reclasificar: bool, cuenta: dict) -> None:
    """Aplica la respuesta pagada REVALIDANDO bajo bloqueo, porque pasó tiempo desde el envío: no
    anulada, no manual, misma naturaleza, mismo texto saneado, categoría activa y de esa
    naturaleza, y ninguna regla activa que coincida ahora (la regla gana a la IA)."""
    palabras = _palabras(s, usuario_id)
    reglas = reglas_activas(s, usuario_id)
    cat = s.scalar(select(Categoria).where(
        Categoria.usuario_id == usuario_id, Categoria.id == cat_id, Categoria.activa.is_(True),
        Categoria.naturaleza == g.naturaleza)) if cat_id else None
    for t in _cargar(s, usuario_id, g.ids, reclasificar, bloquear=True):
        if t.tipo != g.naturaleza or sanear(t.descripcion, palabras) != g.texto:
            continue
        if (regla := elegir_regla(reglas.get(t.tipo, []), t.comercio_normalizado)) is not None:
            _asignar_regla(t, regla)
            cuenta["regla"] += 1
            continue
        if cat is None:
            continue
        resultado = _asignar_ia(t, cat.id, Decimal(CONFIANZA[confianza]))
        if resultado == "asignada":
            cuenta["asignadas"] += 1
        elif resultado == "sugerida":
            cuenta["sugeridas"] += 1


def ejecutar(fabrica: sessionmaker[Session], ia: ServicioIA, usuario_id: UUID, ids: list[UUID], *,
             usar_ia: bool, reclasificar: bool = False, aprobacion: Aprobacion | None = None,
             ids_ia: set[UUID] | None = None) -> dict:
    """Clasifica con reglas, respuestas guardadas y, si `usar_ia` Y hay `aprobacion`, la IA.

    Sin `aprobacion` (lista explícita de textos y categorías que el usuario vio) no sale nada.
    Fases: (A) transacción corta con reglas y caché; (B) llamadas a la IA SIN transacción;
    (C1) la respuesta pagada se guarda en la caché y se confirma; (C2) se aplica, revalidando bajo
    bloqueo. Así un fallo al aplicar no obliga a pagar de nuevo.
    """
    enviar = usar_ia and ia.habilitada and aprobacion is not None
    cuenta = {"asignadas": 0, "sugeridas": 0, "regla": 0, "cache": 0, "enviados": 0, "omitidos": 0}
    limite_op = time.monotonic() + ia.config.ia_timeout_operacion_segundos  # TODA la operación
    estados: list[str] = []
    with fabrica.begin() as s:  # fase A
        bloquear_usuario(s, usuario_id)
        txs = _cargar(s, usuario_id, ids, reclasificar, bloquear=True)
        procesados = len(txs)
        plan = planificar(s, ia, usuario_id, txs, usar_ia=enviar, aprobacion=aprobacion, ids_ia=ids_ia)
        por_id = {t.id: t for t in txs}
        for tid, regla in plan.por_regla:
            _asignar_regla(por_id[tid], regla)
        cuenta["regla"] = len(plan.por_regla)
        for tid, cat_id, conf in plan.por_cache:
            r = _asignar_ia(por_id[tid], cat_id, Decimal(CONFIANZA[conf]))
            cuenta["asignadas"] += r == "asignada"
            cuenta["sugeridas"] += r == "sugerida"
            cuenta["cache"] += r == "asignada"
        s.flush()
    if enviar and plan.grupos:
        for lote in _lotes(plan.grupos):  # fase B + C
            if limite_op - time.monotonic() < MIN_LOTE_S:  # plazo total agotado: no se envía más
                estados.append("no_disponible")
                break
            r = _consultar_lote(fabrica, ia, usuario_id, lote, aprobacion, reclasificar, cuenta, limite_op)
            if r != "omitido":
                estados.append(r)
            if r in ("tope_agotado", "no_disponible", "deshabilitada"):
                break
    asignadas_ia = cuenta["asignadas"] - cuenta["cache"]
    if not ia.habilitada:
        ia_estado = "deshabilitada"
    elif not enviar:
        ia_estado = None
    else:
        fallo = next((e for e in ("tope_agotado", "no_disponible", "respuesta_invalida")
                      if e in estados), None)
        ia_estado = fallo or ("usada" if "usada" in estados else ("cache" if cuenta["cache"] else None))
    return {
        "ia_estado": ia_estado, "procesados": procesados, "por_regla": cuenta["regla"],
        "por_cache": cuenta["cache"], "por_ia": asignadas_ia, "sugeridas": cuenta["sugeridas"],
        "sin_categoria": procesados - cuenta["regla"] - cuenta["asignadas"],
        "textos_enviados": cuenta["enviados"],
        "textos_omitidos": plan.omitidos + cuenta["omitidos"],
    }


def _vigentes(fabrica, usuario_id: UUID, lote: list[Grupo], aprobacion: Aprobacion,
              reclasificar: bool) -> tuple[list[Grupo], dict[str, UUID]]:
    """Relee palabras_ocultar, categorías y movimientos en una transacción corta y vuelve a sanear y
    a comprobar la aprobación: lo que ya no coincide no sale. Se usa antes de CADA lote y de cada
    reintento, porque entre uno y otro el usuario pudo cambiar su configuración."""
    naturaleza = lote[0].naturaleza
    with fabrica.begin() as s:
        palabras = _palabras(s, usuario_id)
        cats, _ = _categorias_enviables(s, usuario_id, palabras)
        txs = {t.id: t for t in _cargar(s, usuario_id, [i for g in lote for i in g.ids],
                                        reclasificar, bloquear=False)}
    nombres = cats.get(naturaleza, {})
    if not nombres or not all((naturaleza, n) in aprobacion.categorias for n in nombres):
        return [], nombres
    buenos = []
    for g in lote:
        if (naturaleza, g.texto) not in aprobacion.textos:
            continue
        ids = [i for i in g.ids if i in txs and txs[i].tipo == naturaleza
               and sanear(txs[i].descripcion, palabras) == g.texto]
        if ids:
            buenos.append(replace(g, ids=ids))
    return buenos, nombres


def _consultar_lote(fabrica, ia: ServicioIA, usuario_id: UUID, lote: list[Grupo],
                    aprobacion: Aprobacion, reclasificar: bool, cuenta: dict, limite: float) -> str:
    naturaleza = lote[0].naturaleza
    buenos, nombres = _vigentes(fabrica, usuario_id, lote, aprobacion, reclasificar)
    cuenta["omitidos"] += len(lote) - len(buenos)
    if not buenos:
        return "omitido"
    lote = [replace(g, clave=clave_item(ia, g.texto, naturaleza, list(nombres))) for g in buenos]
    cod_cat = {f"C{i}": n for i, n in enumerate(nombres, 1)}
    cod_item = {f"T{i}": g for i, g in enumerate(lote, 1)}
    entrada = prompts.entrada_clasificacion(
        naturaleza, cod_cat, {c: g.texto for c, g in cod_item.items()})

    def sigue_vigente() -> bool:  # también antes del reintento
        b, n = _vigentes(fabrica, usuario_id, lote, aprobacion, reclasificar)
        return len(b) == len(lote) and list(n) == list(nombres)

    res = ia.completar(
        usuario_id, proposito=PROPOSITO, sistema=prompts.SISTEMA_CLASIFICACION, entrada=entrada,
        esquema=ESQUEMA_CLASIFICACION, max_tokens=prompts.MAX_TOKENS_CLASIFICACION,
        version_prompt=prompts.VERSION_CLASIFICACION, usar_cache=False,  # caché por ítem, abajo
        validar=lambda d: validar_clasificacion(d, set(cod_item), set(cod_cat)),
        verificar=sigue_vigente, limite=limite)
    if res.codigo == "no_aprobado":  # cambió algo antes de enviar: no salió nada
        cuenta["omitidos"] += len(lote)
        return "omitido"
    if res.estado != "usada":
        return res.estado
    cuenta["enviados"] += len(lote)
    resultados = [(cod_item[codigo], cod_cat.get(cod_c) if cod_c else None, confianza)
                  for codigo, (cod_c, confianza) in res.datos.items()]
    with fabrica.begin() as s:  # C1: lo pagado se guarda y confirma ANTES de aplicarlo
        for g, nombre, confianza in resultados:
            ia.guardar_cache(s, usuario_id, g.clave, PROPOSITO, prompts.VERSION_CLASIFICACION,
                             {"categoria": nombre, "confianza": confianza})
    with fabrica.begin() as s:  # C2: aplicar, revalidando bajo bloqueo
        bloquear_usuario(s, usuario_id)
        for g, nombre, confianza in resultados:
            _aplicar_grupo(s, usuario_id, g, nombres.get(nombre) if nombre else None, confianza,
                           reclasificar, cuenta)
    return "usada"


# ------------------------------------------------------------------------------- privacidad


def obtener_privacidad(s: Session, usuario_id: UUID) -> list[str]:
    return _palabras(s, usuario_id)


def guardar_privacidad(s: Session, usuario_id: UUID, palabras: list[str]) -> list[str]:
    s.execute(update(Usuario).where(Usuario.id == usuario_id).values(palabras_ocultar=palabras))
    return palabras
