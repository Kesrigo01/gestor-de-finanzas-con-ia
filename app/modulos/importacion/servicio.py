"""Perfiles CSV e importaciones: previa, deduplicación y confirmación atómica."""

import hashlib
from collections import defaultdict
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.comun import paginar
from app.config import Config
from app.errores import ErrorApi, no_encontrado
from app.modelos import Cuenta, Importacion, ImportacionFila, PerfilCsv, Transaccion
from app.modulos.importacion import lector
from app.modulos.importacion.huella import asignar_ocurrencias, calcular_huella
from app.modulos.importacion.perfil import ConfigCsv
from app.texto import comercio_normalizado

VENTANA_DIAS = 3

# ---------------------------------------------------------------- perfiles


def obtener_perfil(sesion: Session, usuario_id: UUID, perfil_id: UUID) -> PerfilCsv:
    p = sesion.scalar(
        select(PerfilCsv).where(PerfilCsv.usuario_id == usuario_id, PerfilCsv.id == perfil_id)
    )
    if p is None:
        raise no_encontrado("Perfil")
    return p


def listar_perfiles(sesion, usuario_id, limite, cursor, solo_activos: bool):
    q = select(PerfilCsv).where(PerfilCsv.usuario_id == usuario_id)
    if solo_activos:
        q = q.where(PerfilCsv.activo.is_(True))
    return paginar(sesion, q, PerfilCsv.nombre, PerfilCsv.id, limite, cursor)


def crear_perfil(sesion: Session, usuario_id: UUID, nombre: str, cfg: ConfigCsv) -> PerfilCsv:
    existe = sesion.scalar(
        select(func.count()).select_from(PerfilCsv).where(
            PerfilCsv.usuario_id == usuario_id, PerfilCsv.nombre == nombre
        )
    )
    if existe:
        raise ErrorApi(409, "nombre_duplicado", "Ya existe un perfil con ese nombre")
    p = PerfilCsv(usuario_id=usuario_id, nombre=nombre, version=1, activo=True,
                  configuracion=cfg.model_dump(mode="json"))
    sesion.add(p)
    try:
        sesion.flush()
    except IntegrityError as e:
        raise ErrorApi(409, "nombre_duplicado", "Ya existe un perfil con ese nombre") from e
    return p


def nueva_version(sesion: Session, usuario_id: UUID, perfil_id: UUID, cfg: ConfigCsv) -> PerfilCsv:
    """Las versiones son inmutables: editar crea otra y desactiva la anterior."""
    actual = obtener_perfil(sesion, usuario_id, perfil_id)
    ultima = sesion.scalar(
        select(func.max(PerfilCsv.version)).where(
            PerfilCsv.usuario_id == usuario_id, PerfilCsv.nombre == actual.nombre
        )
    )
    if actual.version != ultima:
        raise ErrorApi(409, "version_obsoleta", "Solo se puede editar la última versión")
    sesion.execute(
        update(PerfilCsv).where(PerfilCsv.usuario_id == usuario_id,
                                PerfilCsv.nombre == actual.nombre).values(activo=False)
    )
    p = PerfilCsv(usuario_id=usuario_id, nombre=actual.nombre, version=ultima + 1, activo=True,
                  configuracion=cfg.model_dump(mode="json"))
    sesion.add(p)
    try:
        sesion.flush()
    except IntegrityError as e:
        raise ErrorApi(409, "conflicto_version", "Otra edición creó esa versión") from e
    return p


def inspeccionar(contenido: bytes, codificacion: str, delimitador: str, comillas: str,
                 filas_omitir: int, tiene_encabezado: bool) -> dict:
    registros = lector.leer_registros(
        lector.decodificar(contenido, codificacion), delimitador, comillas
    )[filas_omitir:]
    registros = [r for r in registros if any(c.strip() for c in r)]
    if not registros:
        raise ErrorApi(422, "archivo_vacio", "El archivo no contiene filas")
    if tiene_encabezado:
        columnas, cuerpo = [c.strip() for c in registros[0]], registros[1:]
    else:
        columnas, cuerpo = [str(i) for i in range(max(len(r) for r in registros[:10]))], registros
    return {"columnas": columnas, "filas": cuerpo[:10], "sugerido": lector.sugerir(contenido)}


# ------------------------------------------------------------- importaciones


def obtener_importacion(sesion, usuario_id: UUID, imp_id: UUID, bloquear=False) -> Importacion:
    q = select(Importacion).where(Importacion.usuario_id == usuario_id, Importacion.id == imp_id)
    i = sesion.scalar(q.with_for_update() if bloquear else q)
    if i is None:
        raise no_encontrado("Importación")
    return i


def purgar_vencidas(sesion: Session) -> int:
    """Descarta las previas vencidas y borra sus filas temporales.

    Bloquea con FOR UPDATE SKIP LOCKED: una importación que se está confirmando (o editando)
    en otra transacción no se toca. UPDATE y DELETE solo alcanzan lo bloqueado y aún en `previa`.
    """
    ids = list(sesion.scalars(
        select(Importacion.id)
        .where(Importacion.estado == "previa", Importacion.expira_en < func.now())
        .with_for_update(skip_locked=True)
    ))
    if ids:
        sesion.execute(delete(ImportacionFila).where(ImportacionFila.importacion_id.in_(ids)))
        sesion.execute(
            update(Importacion)
            .where(Importacion.id.in_(ids), Importacion.estado == "previa")
            .values(estado="descartada")
        )
    return len(ids)


def _existentes(sesion, cuenta_id: UUID, huellas: set[str]) -> dict[str, set[int]]:
    res: dict[str, set[int]] = defaultdict(set)
    if huellas:
        for h, o in sesion.execute(
            select(Transaccion.huella, Transaccion.ocurrencia).where(
                Transaccion.cuenta_id == cuenta_id, Transaccion.huella.in_(huellas)
            )
        ):
            res[h].add(o)
    return res


def _candidatos(sesion, usuario_id, cuenta_id, perfil_id, pares: list[tuple]) -> dict[tuple, Transaccion]:
    """Posible duplicado, por lote: una sola consulta para todas las filas (fecha, importe).

    Criterio: mismo importe, fecha ±3 días, manual o CSV de otro perfil/versión. Preferencia:
    vinculables (manuales sin huella), luego el más cercano en fecha, luego el id.
    """
    if not pares:
        return {}
    fechas = [f for f, _ in pares]
    imp_perfil = select(Importacion.perfil_id).where(
        Importacion.id == Transaccion.importacion_id
    ).scalar_subquery()
    q = select(Transaccion).where(
        Transaccion.usuario_id == usuario_id, Transaccion.cuenta_id == cuenta_id,
        Transaccion.importe.in_({i for _, i in pares}), Transaccion.anulada_en.is_(None),
        Transaccion.fecha.between(min(fechas) - timedelta(days=VENTANA_DIAS),
                                  max(fechas) + timedelta(days=VENTANA_DIAS)),
        (Transaccion.origen == "manual")
        | ((Transaccion.origen == "csv") & (imp_perfil != perfil_id)),
    )
    por_importe: dict = defaultdict(list)
    for t in sesion.scalars(q):
        por_importe[t.importe].append(t)
    resultado = {}
    for fecha, importe in set(pares):
        cercanos = [t for t in por_importe.get(importe, ())
                    if abs((t.fecha - fecha).days) <= VENTANA_DIAS]
        if cercanos:
            resultado[(fecha, importe)] = min(
                cercanos,
                key=lambda t: (not (t.huella is None and t.origen == "manual"),
                               abs((t.fecha - fecha).days), str(t.id)),
            )
    return resultado


def crear_previa(
    sesion: Session, config: Config, usuario_id: UUID, cuenta_id: UUID, perfil_id: UUID,
    contenido: bytes,
) -> Importacion:
    if len(contenido) > config.archivo_max_bytes:
        raise ErrorApi(413, "archivo_demasiado_grande", "El archivo supera el límite de 5 MB")
    if not contenido:
        raise ErrorApi(422, "archivo_vacio", "El archivo está vacío")
    cuenta = sesion.scalar(
        select(Cuenta).where(Cuenta.usuario_id == usuario_id, Cuenta.id == cuenta_id)
    )
    if cuenta is None:
        raise no_encontrado("Cuenta")
    if not cuenta.activa:
        raise ErrorApi(422, "cuenta_inactiva", "La cuenta está inactiva")
    perfil = obtener_perfil(sesion, usuario_id, perfil_id)
    if not perfil.activo:
        raise ErrorApi(409, "perfil_inactivo", "El perfil no es la versión activa")
    sha = hashlib.sha256(contenido).hexdigest()
    ya = sesion.scalar(
        select(func.count()).select_from(Importacion).where(
            Importacion.cuenta_id == cuenta_id, Importacion.archivo_sha256 == sha,
            Importacion.estado == "confirmada",
        )
    )
    if ya:
        raise ErrorApi(409, "archivo_duplicado", "Este archivo ya fue importado en esa cuenta")

    purgar_vencidas(sesion)
    cfg = ConfigCsv.model_validate(perfil.configuracion)
    leidas = lector.leer_csv(contenido, cfg, config.filas_max, config.descripcion_max)

    huellas: list[str | None] = []
    for f in leidas:
        huellas.append(None if f.error else calcular_huella(
            cuenta_id, f.fecha, f.importe, f.descripcion, f.referencia, cfg.referencia_unica))
    ocurr = asignar_ocurrencias(
        huellas, [cfg.referencia_unica and f.referencia is not None for f in leidas]
    )
    existentes = _existentes(sesion, cuenta_id, {h for h in huellas if h})

    imp = Importacion(
        usuario_id=usuario_id, cuenta_id=cuenta_id, perfil_id=perfil_id, archivo_sha256=sha,
        estado="previa", total=len(leidas),
        expira_en=func.now() + timedelta(hours=config.importacion_vigencia_horas),
    )
    sesion.add(imp)
    sesion.flush()

    candidatos = _candidatos(
        sesion, usuario_id, cuenta_id, perfil_id,
        [(f.fecha, f.importe) for f, h, (oc, rep) in zip(leidas, huellas, ocurr, strict=True)
         if not f.error and not rep and oc not in existentes.get(h, ())],
    )
    nuevas = dup = err = 0
    for f, h, (oc, repetida) in zip(leidas, huellas, ocurr, strict=True):
        fila = ImportacionFila(
            usuario_id=usuario_id, importacion_id=imp.id, numero=f.numero, fecha=f.fecha,
            importe=f.importe, tipo=f.tipo, descripcion=f.descripcion, huella=h, ocurrencia=oc,
            enviar_ia=True,
        )
        if f.error:
            fila.estado, fila.accion, fila.error_codigo = "error", "omitir", f.error
            err += 1
        elif repetida or oc in existentes.get(h, ()):
            fila.estado, fila.accion = "duplicada", "omitir"
            dup += 1
        else:
            cand = candidatos.get((f.fecha, f.importe))
            if cand is not None:
                fila.estado, fila.accion = "posible_duplicada", None  # exige decisión
                fila.transaccion_candidata_id = cand.id
            else:
                fila.estado, fila.accion = "nueva", "importar"
            nuevas += 1
        sesion.add(fila)
    imp.nuevas, imp.duplicadas, imp.errores = nuevas, dup, err
    sesion.flush()
    sesion.refresh(imp)
    return imp


def posibles_duplicadas(sesion: Session, imp: Importacion) -> int | None:
    if imp.estado != "previa":
        return None
    return sesion.scalar(
        select(func.count()).select_from(ImportacionFila).where(
            ImportacionFila.importacion_id == imp.id, ImportacionFila.estado == "posible_duplicada"
        )
    )


def listar_filas(sesion, usuario_id, imp_id, limite, cursor, estado: str | None):
    obtener_importacion(sesion, usuario_id, imp_id)
    q = select(ImportacionFila).where(
        ImportacionFila.usuario_id == usuario_id, ImportacionFila.importacion_id == imp_id
    )
    if estado:
        q = q.where(ImportacionFila.estado == estado)
    return paginar(sesion, q, ImportacionFila.numero, ImportacionFila.id, limite, cursor)


def editar_fila(sesion, usuario_id, imp_id: UUID, numero: int, accion, enviar_ia, tipo):
    imp = obtener_importacion(sesion, usuario_id, imp_id, bloquear=True)
    _exigir_vigente(sesion, imp)
    if imp.estado != "previa":
        raise ErrorApi(409, "importacion_no_editable", "La importación ya no está en previa")
    fila = sesion.scalar(
        select(ImportacionFila).where(
            ImportacionFila.importacion_id == imp_id, ImportacionFila.numero == numero,
            ImportacionFila.usuario_id == usuario_id,
        )
    )
    if fila is None:
        raise no_encontrado("Fila")
    if accion is not None:
        if fila.estado == "error" and accion != "omitir":
            raise ErrorApi(422, "fila_con_error", "Una fila con error solo puede omitirse")
        if accion == "vincular":
            cand = None
            if fila.estado == "posible_duplicada" and fila.transaccion_candidata_id:
                cand = sesion.get(Transaccion, fila.transaccion_candidata_id)
            if cand is None or cand.origen != "manual" or cand.huella is not None:
                raise ErrorApi(422, "vinculo_no_aplicable",
                               "Solo se vincula a un movimiento manual sin huella")
            otra = sesion.scalar(
                select(func.count()).select_from(ImportacionFila).where(
                    ImportacionFila.importacion_id == imp_id, ImportacionFila.accion == "vincular",
                    ImportacionFila.transaccion_candidata_id == cand.id,
                    ImportacionFila.numero != numero,
                )
            )
            if otra:
                raise ErrorApi(422, "candidato_ya_vinculado",
                               "Otra fila ya se vincula a ese movimiento")
        fila.accion = accion
    if enviar_ia is not None:
        fila.enviar_ia = enviar_ia
    if tipo is not None:
        if fila.estado == "error":
            raise ErrorApi(422, "fila_con_error", "Una fila con error no tiene tipo")
        fila.tipo = tipo
    sesion.flush()
    return fila


def _exigir_vigente(sesion: Session, imp: Importacion) -> None:
    """410 para toda importación no confirmada pasada su `expira_en`, la haya purgado ya o no.

    Una descartada por el usuario antes de vencer devuelve 409 mientras esté vigente; pasado
    `expira_en` ya no se distingue de una purgada (sin columnas nuevas) y devuelve 410.
    """
    if imp.estado != "confirmada" and sesion.scalar(select(func.now() > imp.expira_en)):
        raise ErrorApi(410, "importacion_vencida", "La previa venció; vuelva a cargar el archivo")


def descartar(sesion: Session, usuario_id: UUID, imp_id: UUID) -> Importacion:
    imp = obtener_importacion(sesion, usuario_id, imp_id, bloquear=True)
    if imp.estado == "confirmada":
        raise ErrorApi(409, "importacion_confirmada", "Una importación confirmada no se descarta")
    if imp.estado == "previa":
        sesion.execute(delete(ImportacionFila).where(ImportacionFila.importacion_id == imp.id))
        imp.estado = "descartada"
        sesion.flush()
    return imp


def confirmar(sesion: Session, usuario_id: UUID, imp_id: UUID, aceptar_errores: bool,
              colector: dict | None = None) -> Importacion:
    """Atómica e idempotente. Bloquea importación y cuenta; recalcula duplicados; inserta.

    `colector` (opcional) recibe `ids` de los movimientos creados e `ids_ia` de los que el usuario
    dejó habilitados para la IA, para clasificarlos DESPUÉS del commit (arquitectura §5 paso 6).
    """
    imp = obtener_importacion(sesion, usuario_id, imp_id, bloquear=True)
    if imp.estado == "confirmada":
        return imp  # repetir devuelve el mismo resultado
    _exigir_vigente(sesion, imp)
    if imp.estado == "descartada":
        raise ErrorApi(409, "importacion_descartada", "La importación fue descartada")
    cuenta = sesion.scalar(
        select(Cuenta).where(Cuenta.usuario_id == usuario_id, Cuenta.id == imp.cuenta_id)
        .with_for_update()
    )
    if cuenta is None or not cuenta.activa:
        raise ErrorApi(422, "cuenta_inactiva", "La cuenta está inactiva")
    ya = sesion.scalar(
        select(func.count()).select_from(Importacion).where(
            Importacion.cuenta_id == imp.cuenta_id, Importacion.archivo_sha256 == imp.archivo_sha256,
            Importacion.estado == "confirmada",
        )
    )
    if ya:
        raise ErrorApi(409, "archivo_duplicado", "Este archivo ya fue importado en esa cuenta")

    filas = list(sesion.scalars(
        select(ImportacionFila).where(ImportacionFila.importacion_id == imp.id)
        .order_by(ImportacionFila.numero)
    ))
    if any(f.estado == "posible_duplicada" and f.accion is None for f in filas):
        raise ErrorApi(409, "decision_pendiente", "Hay posibles duplicados sin decidir")
    if any(f.estado == "error" for f in filas) and not aceptar_errores:
        raise ErrorApi(409, "errores_sin_aceptar", "Hay filas con error; acepte omitirlas")

    existentes = _existentes(sesion, imp.cuenta_id, {f.huella for f in filas if f.huella})
    usadas: dict[str, set[int]] = defaultdict(set)  # ocurrencias en uso (BD + esta confirmación)
    for h, s in existentes.items():
        usadas[h] |= s

    def _libre(f) -> bool:
        return f.ocurrencia not in usadas[f.huella]

    importar, vincular, forzadas = [], [], []
    for f in filas:  # primera pasada: filas normales, recalculando duplicados
        if f.estado == "error" or f.accion in (None, "omitir"):
            continue
        forzada = f.estado == "duplicada"
        if forzada:
            forzadas.append(f)
        elif not _libre(f):
            f.estado, f.accion = "duplicada", "omitir"  # apareció otro igual tras la previa
        else:
            usadas[f.huella].add(f.ocurrencia)
            (vincular if f.accion == "vincular" else importar).append(f)
    for f in forzadas:  # el usuario eligió importar un duplicado: ocurrencia max+1
        f.ocurrencia = max(usadas[f.huella], default=0) + 1
        usadas[f.huella].add(f.ocurrencia)
        importar.append(f)

    for f in vincular:
        t = sesion.scalar(
            select(Transaccion).where(
                Transaccion.usuario_id == usuario_id, Transaccion.id == f.transaccion_candidata_id,
                Transaccion.cuenta_id == imp.cuenta_id, Transaccion.origen == "manual",
                Transaccion.huella.is_(None), Transaccion.anulada_en.is_(None),
            ).with_for_update()
        )
        if t is None:
            raise ErrorApi(409, "vinculo_invalido", "El movimiento a vincular ya no está disponible")
        t.huella, t.ocurrencia = f.huella, f.ocurrencia  # conserva sus datos
    nuevas_tx: list[tuple[Transaccion, bool]] = []
    for f in sorted(importar, key=lambda x: x.numero):
        tx = Transaccion(
            usuario_id=usuario_id, cuenta_id=imp.cuenta_id, importacion_id=imp.id, fecha=f.fecha,
            importe=f.importe, tipo=f.tipo, descripcion=f.descripcion,
            comercio_normalizado=comercio_normalizado(f.descripcion), origen="csv",
            origen_categoria="ninguno", huella=f.huella, ocurrencia=f.ocurrencia,
        )
        sesion.add(tx)
        nuevas_tx.append((tx, f.enviar_ia))
    try:
        sesion.flush()  # la restricción única es la garantía final ante concurrencia
    except IntegrityError as e:
        raise ErrorApi(409, "duplicado_concurrente", "Conflicto con otra importación") from e

    errores = sum(1 for f in filas if f.estado == "error")
    imp.nuevas = len(importar)
    imp.duplicadas = imp.total - errores - len(importar)  # no importadas (duplicadas, omitidas, vinculadas)
    imp.errores = errores
    imp.estado, imp.confirmada_en = "confirmada", func.now()
    sesion.execute(delete(ImportacionFila).where(ImportacionFila.importacion_id == imp.id))
    try:
        sesion.flush()
    except IntegrityError as e:
        raise ErrorApi(409, "archivo_duplicado", "Este archivo ya fue importado") from e
    sesion.refresh(imp)
    if colector is not None:
        colector["ids"] = [t.id for t, _ in nuevas_tx]
        colector["ids_ia"] = {t.id for t, ia in nuevas_tx if ia}
    return imp
