"""Resumen mensual: cifras por SQL, redacción por IA aprobada o plantilla local (arquitectura §7).

`GET` nunca llama a la IA. `generar` sigue el orden de la t4: transacción corta, llamada sin
transacción abierta, y escritura bajo bloqueo con el mismo `datos` con el que se redactó.
"""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.comun import fecha_a_mes
from app.errores import ErrorApi
from app.modelos import Resumen
from app.modulos.clasificacion.servicio import bloquear_usuario
from app.modulos.ia import aprobacion, plantillas, prompts
from app.modulos.ia.servicio import ServicioIA
from app.modulos.ia.validador import ErrorValidacion
from app.modulos.resumenes import hechos
from app.umbrales import Umbrales

PROPOSITO = "resumen"
ESQUEMA = {
    "type": "object",
    "properties": {"plantilla": {"type": "string"}},
    "required": ["plantilla"],
    "additionalProperties": False,
}


@dataclass
class Solicitud:
    entrada: dict
    huella: str
    permitidos: list[str]
    esperados: list


def solicitud(datos: dict) -> Solicitud:
    entrada = hechos.entrada_ia(datos)
    return Solicitud(entrada, aprobacion.huella(PROPOSITO, prompts.VERSION_RESUMEN, entrada),
                     entrada["marcadores_permitidos"], hechos.esperados(datos))


def _validador(sol: Solicitud, umbrales: Umbrales):
    def validar(crudo: object) -> str:
        if not isinstance(crudo, dict) or set(crudo) != {"plantilla"}:
            raise ErrorValidacion("forma_invalida")
        texto = plantillas.validar_plantilla(crudo["plantilla"], sol.permitidos, hechos.OBLIGATORIOS,
                                             umbrales.numerales, max_caracteres=700)
        plantillas.validar_coherencia(texto, sol.esperados)
        return texto
    return validar


def _salida(datos: dict, fila: Resumen | None, ia_estado: str | None = None) -> dict:
    """Respuesta de la API. Con fila: lo guardado (y si quedó desactualizado); sin ella, las cifras
    actuales sin texto."""
    actuales = hechos.hash_datos(datos)
    if fila is None:
        return {"mes": datos["mes"], "estado": "sin_generar", "datos": datos, "texto": None,
                "origen": None, "ia_estado": ia_estado, "generado_en": None,
                "desactualizado": False}
    return {"mes": datos["mes"], "estado": "vigente" if fila.datos_hash == actuales else "desactualizado",
            "datos": fila.datos, "texto": fila.texto, "origen": fila.origen,
            "ia_estado": ia_estado or fila.ia_estado, "generado_en": fila.actualizado_en,
            "desactualizado": fila.datos_hash != actuales}


def _fila(s: Session, usuario_id: UUID, mes: date) -> Resumen | None:
    return s.scalar(select(Resumen).where(Resumen.usuario_id == usuario_id, Resumen.mes == mes))


def obtener(s: Session, usuario_id: UUID, mes: date) -> dict:
    """Solo lectura: lo guardado y si sigue vigente. Nunca llama a la IA."""
    return _salida(hechos.calcular_datos(s, usuario_id, mes), _fila(s, usuario_id, mes))


def previa(fabrica: sessionmaker[Session], ia: ServicioIA, usuario_id: UUID, mes: date) -> dict:
    """Lo que `generar` enviaría con IA: la entrada exacta y su huella. No escribe ni llama a la IA."""
    with fabrica.begin() as s:
        datos = hechos.calcular_datos(s, usuario_id, mes)
    uso = aprobacion.estado_uso(fabrica, ia)
    solicitudes = []
    if datos["tiene_datos"] and uso["ia_estado"] is None:
        sol = solicitud(datos)
        solicitudes = [{"proposito": PROPOSITO, "sistema": prompts.SISTEMA_RESUMEN,
                        "entrada": sol.entrada, "huella": sol.huella}]
    return {**uso, "solicitudes": solicitudes}


def generar(fabrica: sessionmaker[Session], ia: ServicioIA, umbrales: Umbrales, usuario_id: UUID,
            mes: date, *, usar_ia: bool, aprobadas: frozenset[str]) -> dict:
    if not usar_ia:
        return _generar(fabrica, ia, umbrales, usuario_id, mes, usar_ia=False, aprobadas=aprobadas)
    # un solo envío a la IA a la vez por mes (doble clic, dos pestañas)
    with aprobacion.candado_generacion(fabrica, usuario_id, fecha_a_mes(mes), PROPOSITO):
        return _generar(fabrica, ia, umbrales, usuario_id, mes, usar_ia=True, aprobadas=aprobadas)


def _generar(fabrica: sessionmaker[Session], ia: ServicioIA, umbrales: Umbrales, usuario_id: UUID,
             mes: date, *, usar_ia: bool, aprobadas: frozenset[str]) -> dict:
    with fabrica.begin() as s:
        datos = hechos.calcular_datos(s, usuario_id, mes)
    if not datos["tiene_datos"]:
        raise ErrorApi(409, "mes_sin_datos", f"No hay movimientos en {fecha_a_mes(mes)}")
    plantilla, origen, ia_estado, clave, huella = None, "plantilla", None, None, None

    if usar_ia:
        uso = aprobacion.estado_uso(fabrica, ia)
        if uso["ia_estado"] is not None:
            ia_estado = uso["ia_estado"]
        else:
            sol = solicitud(datos)
            if sol.huella not in aprobadas:
                raise ErrorApi(409, "aprobacion_invalida",
                               "Lo que se enviaría a la IA cambió o no fue aprobado: revise la previa")

            def sigue_aprobada() -> bool:  # se relee todo antes de enviar (y de reintentar)
                with fabrica.begin() as s:
                    actual = hechos.calcular_datos(s, usuario_id, mes)
                return actual["tiene_datos"] and solicitud(actual).huella in aprobadas

            res = ia.completar(
                usuario_id, proposito=PROPOSITO, sistema=prompts.SISTEMA_RESUMEN,
                entrada=sol.entrada, esquema=ESQUEMA, max_tokens=prompts.MAX_TOKENS_RESUMEN,
                version_prompt=prompts.VERSION_RESUMEN, validar=_validador(sol, umbrales),
                verificar=sigue_aprobada)
            ia_estado = "no_disponible" if res.codigo == "no_aprobado" else res.estado
            if res.estado in ("usada", "cache"):
                plantilla, origen, huella = res.datos, "ia", sol.huella
                clave = ia.clave_cache(PROPOSITO, prompts.VERSION_RESUMEN, ESQUEMA, sol.entrada)

    with fabrica.begin() as s:
        bloquear_usuario(s, usuario_id)
        # Se recalcula bajo el bloqueo: lo guardado y su texto salen de las MISMAS cifras actuales.
        datos = hechos.calcular_datos(s, usuario_id, mes)
        if not datos["tiene_datos"]:
            raise ErrorApi(409, "mes_sin_datos", f"No hay movimientos en {fecha_a_mes(mes)}")
        if plantilla is not None and (
                solicitud(datos).huella != huella
                or not plantillas.marcadores(plantilla) <= set(hechos.valores(datos))):
            plantilla, origen, clave = None, "plantilla", None  # los hechos cambiaron: texto local
        if plantilla is None:
            plantilla = hechos.plantilla_local(datos)
        texto = plantillas.renderizar(plantilla, hechos.valores(datos))
        respuesta_id = aprobacion.id_respuesta(s, usuario_id, clave) if clave else None
        campos = {"datos": datos, "datos_hash": hechos.hash_datos(datos), "plantilla": plantilla,
                  "texto": texto, "origen": origen, "respuesta_ia_id": respuesta_id,
                  "ia_estado": ia_estado}
        s.execute(pg_insert(Resumen).values(usuario_id=usuario_id, mes=mes, **campos)
                  .on_conflict_do_update(index_elements=["usuario_id", "mes"], set_=campos))
        fila = _fila(s, usuario_id, mes)
        s.refresh(fila)
        return _salida(datos, fila, ia_estado)
