"""Consejos de ahorro: reglas detectan, la IA (aprobada) o una plantilla local explican (§7).

Solo meses completos. `GET` nunca llama a la IA ni escribe. Regenerar: lo que ya no aplica pasa a
`obsoleto`, lo nuevo se crea, y un consejo descartado sigue descartado mientras no cambie su
evidencia (su hash). El orden de escritura es el de la t4: lectura corta, IA sin transacción
abierta y escritura bajo el bloqueo por usuario.
"""

import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.errores import ErrorApi, no_encontrado
from app.formato import sumar_meses
from app.modelos import Consejo
from app.modulos.clasificacion.servicio import bloquear_usuario
from app.modulos.consejos import reglas as R
from app.modulos.ia import aprobacion, plantillas, prompts
from app.modulos.ia.servicio import ServicioIA
from app.modulos.ia.validador import ErrorValidacion
from app.modulos.tablero.servicio import mes_actual
from app.umbrales import Umbrales

PROPOSITO = "consejo"
ESQUEMA = {
    "type": "object",
    "properties": {"plantilla": {"type": "string"}},
    "required": ["plantilla"],
    "additionalProperties": False,
}

_GASTO_CATEGORIA = text("""
SELECT CAST(date_trunc('month', fecha) AS date) AS mes, CAST(categoria_id AS text) AS categoria,
       -sum(importe) AS gasto
FROM transacciones
WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL AND categoria_id IS NOT NULL
  AND fecha >= :desde AND fecha < :hasta
GROUP BY 1, 2
""")
_MESES_CON_DATOS = text("""
SELECT DISTINCT CAST(date_trunc('month', fecha) AS date) AS mes FROM transacciones
WHERE usuario_id = :u AND anulada_en IS NULL AND fecha >= :desde AND fecha < :hasta
""")
_PRESUPUESTOS = text("""
SELECT CAST(p.categoria_id AS text) AS categoria_id, c.nombre, p.importe AS presupuesto,
       COALESCE(g.gasto, 0) AS gastado
FROM presupuestos p
JOIN categorias c ON c.usuario_id = p.usuario_id AND c.id = p.categoria_id
LEFT JOIN (
  SELECT categoria_id, -sum(importe) AS gasto FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL
    AND fecha >= :mes AND fecha < :hasta GROUP BY categoria_id) g ON g.categoria_id = p.categoria_id
WHERE p.usuario_id = :u AND p.mes = :mes AND p.importe > 0
ORDER BY c.nombre, p.categoria_id
""")
_NOMBRES = text("""
SELECT CAST(id AS text) AS id, nombre FROM categorias WHERE usuario_id = :u""")
_IDS_CATEGORIA = text("""
SELECT CAST(categoria_id AS text) AS categoria, CAST(id AS text) AS id FROM (
  SELECT id, categoria_id, row_number() OVER (PARTITION BY categoria_id ORDER BY importe, id) AS n
  FROM transacciones
  WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL AND categoria_id IS NOT NULL
    AND fecha >= :mes AND fecha < :hasta AND categoria_id = ANY(CAST(:cats AS uuid[]))) x
WHERE n <= :max ORDER BY categoria, n
""")
_TOTAL_CATEGORIA = text("""
SELECT CAST(categoria_id AS text) AS categoria, count(*) AS n FROM transacciones
WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL AND categoria_id IS NOT NULL
  AND fecha >= :mes AND fecha < :hasta AND categoria_id = ANY(CAST(:cats AS uuid[]))
GROUP BY categoria_id
""")
_CARGOS = text("""
SELECT comercio_normalizado AS comercio, CAST(id AS text) AS id, fecha, -importe AS importe
FROM transacciones
WHERE usuario_id = :u AND tipo = 'gasto' AND anulada_en IS NULL AND importe < 0
  AND comercio_normalizado <> '' AND fecha >= :desde AND fecha < :hasta
ORDER BY comercio_normalizado, fecha, id
""")


def mes_completo(mes: date) -> bool:
    return mes < mes_actual()


def _ids_y_totales(s: Session, usuario_id: UUID, mes: date, cats: list[str]
                   ) -> tuple[dict[str, list[str]], dict[str, int]]:
    ids: dict[str, list[str]] = defaultdict(list)
    if not cats:
        return ids, {}
    p = {"u": usuario_id, "mes": mes, "hasta": sumar_meses(mes, 1), "cats": cats}
    for f in s.execute(_IDS_CATEGORIA, {**p, "max": R.MAX_IDS}).mappings():
        ids[f["categoria"]].append(f["id"])
    return ids, {f["categoria"]: f["n"] for f in s.execute(_TOTAL_CATEGORIA, p).mappings()}


def detectar(s: Session, usuario_id: UUID, mes: date, u: Umbrales) -> list[R.Hallazgo]:
    """Las cuatro reglas sobre `mes`, en orden estable y acotadas a `max_consejos`."""
    hasta = sumar_meses(mes, 1)
    nombres = {f["id"]: f["nombre"] for f in s.execute(_NOMBRES, {"u": usuario_id}).mappings()}
    n = u.exceso.meses_base
    desde_base = sumar_meses(mes, -n)
    gasto: dict[date, dict[str, Decimal]] = defaultdict(dict)
    for f in s.execute(_GASTO_CATEGORIA, {"u": usuario_id, "desde": desde_base, "hasta": hasta}).mappings():
        gasto[f["mes"]][f["categoria"]] = f["gasto"]
    con_datos = {f["mes"] for f in s.execute(
        _MESES_CON_DATOS, {"u": usuario_id, "desde": desde_base, "hasta": mes}).mappings()}
    base = [(m, gasto.get(m, {})) for m in (sumar_meses(mes, -i) for i in range(n, 0, -1))
            if m in con_datos]
    gasto_mes = {c: g for c, g in gasto.get(mes, {}).items() if g > 0}
    filas_p = s.execute(_PRESUPUESTOS, {"u": usuario_id, "mes": mes, "hasta": hasta}).mappings()
    lineas = [dict(f) for f in filas_p]
    excedidas = (ln["categoria_id"] for ln in lineas if ln["gastado"] > ln["presupuesto"])
    cats_ids = sorted({*gasto_mes, *excedidas})
    ids, totales = _ids_y_totales(s, usuario_id, mes, cats_ids)

    cargos: dict[str, list[R.Cargo]] = defaultdict(list)
    ventana = sumar_meses(mes, -u.suscripcion.ventana_meses)
    for f in s.execute(_CARGOS, {"u": usuario_id, "desde": ventana, "hasta": hasta}).mappings():
        cargos[f["comercio"]].append(R.Cargo(f["id"], f["fecha"], f["importe"]))

    todos = [*R.evaluar_presupuesto(mes, lineas, ids, totales),
             *R.evaluar_exceso(mes, gasto_mes, base, nombres, ids, totales, u),
             *R.evaluar_recurrentes(mes, cargos, u)]
    prioridad = {r: i for i, r in enumerate(R.REGLAS)}
    todos.sort(key=lambda h: (prioridad[h.regla], -h.orden, h.clave))
    return todos[:u.max_consejos]


# -- listado ------------------------------------------------------------------------------------
def _filas(s: Session, usuario_id: UUID, mes: date) -> list[Consejo]:
    q = select(Consejo).where(Consejo.usuario_id == usuario_id, Consejo.mes == mes)
    orden = {r: i for i, r in enumerate(R.REGLAS)}
    return sorted(s.scalars(q), key=lambda c: (orden.get(c.regla, 99), c.clave))


def a_dict(c: Consejo) -> dict:
    return {"id": c.id, "mes": R.mes_txt(c.mes), "regla": c.regla, "clave": c.clave,
            "evidencia": c.evidencia, "texto": c.texto, "origen": c.origen, "estado": c.estado,
            "actualizado_en": c.actualizado_en}


def listar(s: Session, usuario_id: UUID, mes: date, u: Umbrales) -> dict:
    """Solo lectura. `estado`: no_disponible (mes sin terminar), sin_generar, vigente o
    desactualizado (los consejos guardados ya no coinciden con lo que detectan las reglas hoy)."""
    base = {"mes": R.mes_txt(mes), "completo": mes_completo(mes)}
    if not base["completo"]:
        return {**base, "estado": "no_disponible", "detectados": 0, "items": []}
    filas = _filas(s, usuario_id, mes)
    vivos = {(h.regla, h.clave): R.hash_evidencia(h.evidencia) for h in detectar(s, usuario_id, mes, u)}
    guardados = {(c.regla, c.clave): c for c in filas}
    if not filas:
        estado = "sin_generar" if vivos else "vigente"
    else:
        al_dia = all(k in guardados and guardados[k].evidencia_hash == h and guardados[k].estado != "obsoleto"
                     for k, h in vivos.items())
        sobran = any(c.estado == "activo" and k not in vivos for k, c in guardados.items())
        estado = "vigente" if al_dia and not sobran else "desactualizado"
    return {**base, "estado": estado, "detectados": len(vivos),
            "items": [a_dict(c) for c in filas]}


# -- IA -----------------------------------------------------------------------------------------
@dataclass
class Redaccion:
    regla: str
    clave: str
    entrada: dict
    huella: str
    permitidos: list[str]
    obligatorios: tuple[str, ...]
    esperados: list


def _redaccion(h: R.Hallazgo) -> Redaccion:
    permitidos = sorted(R.valores_marcadores(h.evidencia))
    entrada = {"regla": h.regla, "hechos": R.hechos_cualitativos(h.regla, h.evidencia),
               "marcadores_permitidos": permitidos,
               "marcadores_obligatorios": list(R.OBLIGATORIOS[h.regla])}
    return Redaccion(h.regla, h.clave, entrada,
                     aprobacion.huella(PROPOSITO, prompts.VERSION_CONSEJO, entrada), permitidos,
                     R.OBLIGATORIOS[h.regla],
                     R.esperados(h.regla))


def _requieren_texto(vivos: list[R.Hallazgo], guardados: dict[tuple[str, str], Consejo],
                     usar_ia: bool) -> list[R.Hallazgo]:
    """Nuevos, con evidencia cambiada, o (con IA) los que solo tienen plantilla local. Un descartado
    con la misma evidencia no se toca."""
    res = []
    for h in vivos:
        c = guardados.get((h.regla, h.clave))
        igual = c is not None and c.evidencia_hash == R.hash_evidencia(h.evidencia)
        if not igual or (c.estado == "obsoleto") or \
                (usar_ia and c.estado == "activo" and c.origen == "plantilla"):
            res.append(h)
    return res


def _para_ia(pendientes: list[R.Hallazgo], u: Umbrales) -> list[Redaccion]:
    """Entradas distintas, en orden, con el tope de llamadas por generación. Es lo que la previa
    muestra y lo único que `generar` puede enviar."""
    vistas: dict[str, Redaccion] = {}
    for h in pendientes:
        r = _redaccion(h)
        if r.huella not in vistas and len(vistas) < u.max_llamadas_ia:
            vistas[r.huella] = r
    return list(vistas.values())


def _planificar(s: Session, usuario_id: UUID, mes: date, u: Umbrales, usar_ia: bool):
    vivos = detectar(s, usuario_id, mes, u)
    guardados = {(c.regla, c.clave): c for c in _filas(s, usuario_id, mes)}
    pendientes = _requieren_texto(vivos, guardados, usar_ia)
    return vivos, guardados, pendientes


def _exigir_completo(mes: date) -> None:
    if not mes_completo(mes):
        raise ErrorApi(409, "mes_incompleto", "Los consejos se generan solo para meses completos")


def previa(fabrica: sessionmaker[Session], ia: ServicioIA, u: Umbrales, usuario_id: UUID,
           mes: date) -> dict:
    _exigir_completo(mes)
    with fabrica.begin() as s:
        _, _, pendientes = _planificar(s, usuario_id, mes, u, usar_ia=True)
    uso = aprobacion.estado_uso(fabrica, ia)
    solicitudes = []
    if uso["ia_estado"] is None:
        solicitudes = [{"proposito": PROPOSITO, "sistema": prompts.SISTEMA_CONSEJO,
                        "entrada": r.entrada, "huella": r.huella} for r in _para_ia(pendientes, u)]
    return {**uso, "solicitudes": solicitudes}


def _validador(r: Redaccion, u: Umbrales):
    def validar(crudo: object) -> str:
        if not isinstance(crudo, dict) or set(crudo) != {"plantilla"}:
            raise ErrorValidacion("forma_invalida")
        texto = plantillas.validar_plantilla(crudo["plantilla"], r.permitidos, r.obligatorios,
                                             u.numerales, max_caracteres=500)
        plantillas.validar_coherencia(texto, r.esperados)
        return texto
    return validar


def _redactar_con_ia(fabrica, ia: ServicioIA, u: Umbrales, usuario_id: UUID, mes: date,
                     redacciones: list[Redaccion], aprobadas: frozenset[str]
                     ) -> tuple[dict[str, tuple[str, str]], str | None]:
    """Devuelve `{huella: (plantilla, clave_cache)}` y el estado resumido de la IA."""
    if any(r.huella not in aprobadas for r in redacciones):
        raise ErrorApi(409, "aprobacion_invalida",
                       "Lo que se enviaría a la IA cambió o no fue aprobado: revise la previa")
    if not redacciones:
        return {}, None

    def siguen_aprobadas() -> set[str]:
        with fabrica.begin() as s:
            _, _, pend = _planificar(s, usuario_id, mes, u, usar_ia=True)
        return {r.huella for r in _para_ia(pend, u)}

    limite = time.monotonic() + ia.config.ia_timeout_operacion_segundos
    listas: dict[str, tuple[str, str]] = {}
    estados: list[str] = []
    for r in redacciones:
        res = ia.completar(
            usuario_id, proposito=PROPOSITO, sistema=prompts.SISTEMA_CONSEJO, entrada=r.entrada,
            esquema=ESQUEMA, max_tokens=prompts.MAX_TOKENS_CONSEJO,
            version_prompt=prompts.VERSION_CONSEJO, validar=_validador(r, u),
            verificar=lambda r=r: r.huella in siguen_aprobadas() and r.huella in aprobadas,
            limite=limite)
        estados.append("no_disponible" if res.codigo == "no_aprobado" else res.estado)
        if res.estado in ("usada", "cache"):
            listas[r.huella] = (res.datos, ia.clave_cache(
                PROPOSITO, prompts.VERSION_CONSEJO, ESQUEMA, r.entrada))
        elif res.estado in ("deshabilitada", "tope_agotado"):
            break  # no se insiste: el resto usa plantilla local
    for malo in ("tope_agotado", "deshabilitada", "respuesta_invalida", "no_disponible"):
        if malo in estados:
            return listas, malo
    return listas, "usada" if "usada" in estados else "cache"


# -- generar ------------------------------------------------------------------------------------
def generar(fabrica: sessionmaker[Session], ia: ServicioIA, u: Umbrales, usuario_id: UUID,
            mes: date, *, usar_ia: bool, aprobadas: frozenset[str]) -> dict:
    _exigir_completo(mes)
    if not usar_ia:
        return _generar(fabrica, ia, u, usuario_id, mes, usar_ia=False, aprobadas=aprobadas)
    # un solo envío a la IA a la vez por mes (doble clic, dos pestañas)
    with aprobacion.candado_generacion(fabrica, usuario_id, R.mes_txt(mes), PROPOSITO):
        return _generar(fabrica, ia, u, usuario_id, mes, usar_ia=True, aprobadas=aprobadas)


def _generar(fabrica: sessionmaker[Session], ia: ServicioIA, u: Umbrales, usuario_id: UUID,
             mes: date, *, usar_ia: bool, aprobadas: frozenset[str]) -> dict:
    with fabrica.begin() as s:
        _, _, pendientes = _planificar(s, usuario_id, mes, u, usar_ia)
    ia_estado: str | None = None
    ia_plantillas: dict[str, tuple[str, str]] = {}
    if usar_ia:
        uso = aprobacion.estado_uso(fabrica, ia)
        if uso["ia_estado"] is not None:
            ia_estado = uso["ia_estado"]
        else:
            ia_plantillas, ia_estado = _redactar_con_ia(
                fabrica, ia, u, usuario_id, mes, _para_ia(pendientes, u), aprobadas)

    with fabrica.begin() as s:
        bloquear_usuario(s, usuario_id)
        # Se recalcula bajo el bloqueo: lo que se guarda sale de la evidencia de ESTE momento.
        vivos, guardados, pendientes = _planificar(s, usuario_id, mes, u, usar_ia)
        a_texto = {(h.regla, h.clave) for h in pendientes}
        for h in vivos:
            llave, hash_ev = (h.regla, h.clave), R.hash_evidencia(h.evidencia)
            c = guardados.get(llave)
            igual = c is not None and c.evidencia_hash == hash_ev
            if c is not None and igual and llave not in a_texto:
                continue  # mismo hecho y texto vigente: respeta incluso el descarte
            plantilla, origen, clave = R.PLANTILLAS_LOCALES[h.regla], "plantilla", None
            r = _redaccion(h)
            if r.huella in ia_plantillas:
                (plantilla, clave), origen = ia_plantillas[r.huella], "ia"
            texto = plantillas.renderizar(plantilla, R.valores_marcadores(h.evidencia))
            campos = {"evidencia": h.evidencia, "evidencia_hash": hash_ev, "plantilla": plantilla,
                      "texto": texto, "origen": origen,
                      "respuesta_ia_id": aprobacion.id_respuesta(s, usuario_id, clave) if clave else None}
            if c is None:
                s.add(Consejo(usuario_id=usuario_id, mes=mes, regla=h.regla, clave=h.clave,
                              estado="activo", **campos))
            else:
                for k, v in campos.items():
                    setattr(c, k, v)
                if not igual or c.estado == "obsoleto":
                    c.estado = "activo"  # evidencia nueva: vuelve a mostrarse aunque estuviera descartado
        vivas = {(h.regla, h.clave) for h in vivos}
        for llave, c in guardados.items():
            if llave not in vivas and c.estado == "activo":
                c.estado = "obsoleto"
        s.flush()
        return {**listar(s, usuario_id, mes, u), "ia_estado": ia_estado}


def cambiar_estado(s: Session, usuario_id: UUID, consejo_id: UUID, estado: str) -> Consejo:
    c = s.scalar(select(Consejo).where(Consejo.usuario_id == usuario_id, Consejo.id == consejo_id)
                 .with_for_update())
    if c is None:
        raise no_encontrado("Consejo")
    if c.estado == "obsoleto":
        raise ErrorApi(409, "consejo_obsoleto", "El consejo ya no aplica: regenere los consejos del mes")
    c.estado = estado
    return c
