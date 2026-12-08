"""Servicio de IA aislado: caché por usuario, tope, validación y un único reintento propio.

Ningún método de este servicio mantiene una transacción abierta mientras espera al proveedor, y
todos usan su propia sesión de la fábrica (nunca la sesión por petición).
"""

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.config import Config
from app.modelos import RespuestaIA
from app.modulos.ia import prompts
from app.modulos.ia.proveedor import PRECIOS, ErrorProveedor, ProveedorIA, SolicitudIA
from app.modulos.ia.tope import Tope, costo_usd, mes_actual, reserva_maxima
from app.modulos.ia.validador import ErrorValidacion

registro = logging.getLogger("gestor.ia")

MIN_REINTENTO_S = 1.0  # sin al menos esto de plazo, no se reintenta
ESTADOS = ("usada", "cache", "deshabilitada", "tope_agotado", "no_disponible", "respuesta_invalida")


@dataclass
class ResultadoIA:
    estado: str
    datos: object | None = None
    codigo: str | None = None


def _canonico(x: object) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class ServicioIA:
    def __init__(self, fabrica: sessionmaker[Session], config: Config,
                 proveedor: ProveedorIA | None, *, mes: Callable[[], date] = mes_actual,
                 dormir: Callable[[float], None] = time.sleep):
        self.fabrica, self.config, self.proveedor, self.dormir = fabrica, config, proveedor, dormir
        self.tope = Tope(fabrica, config.ia_tope_usd_mensual,
                         reserva_vieja_minutos=config.ia_reserva_vieja_minutos, mes=mes)
        self.mes = mes

    # -- estado -------------------------------------------------------------------------------
    @property
    def modelo(self) -> str:
        return self.config.ia_modelo

    def motivo_deshabilitada(self) -> str | None:
        if not self.config.ia_habilitada:
            return "ia_apagada"
        if self.config.ia_tope_usd_mensual <= 0:
            return "tope_cero"
        if self.modelo not in PRECIOS:
            return "sin_precio"
        if self.proveedor is None:
            return "sin_clave"
        return None

    @property
    def habilitada(self) -> bool:
        return self.motivo_deshabilitada() is None

    # -- caché (por usuario) ---------------------------------------------------------------------
    def clave_cache(self, proposito: str, version_prompt: str, esquema: dict, entrada: object) -> str:
        return hashlib.sha256(_canonico(
            {"p": proposito, "m": self.modelo, "v": version_prompt, "e": esquema, "i": entrada}
        ).encode()).hexdigest()

    @staticmethod
    def buscar_cache(s: Session, usuario_id: UUID, clave: str):
        return s.scalar(select(RespuestaIA.respuesta).where(
            RespuestaIA.usuario_id == usuario_id, RespuestaIA.clave == clave))

    def guardar_cache(self, s: Session, usuario_id: UUID, clave: str, proposito: str,
                      version_prompt: str, respuesta: object) -> None:
        s.execute(pg_insert(RespuestaIA).values(
            usuario_id=usuario_id, proposito=proposito, clave=clave, modelo=self.modelo,
            version_prompt=version_prompt, respuesta=respuesta).on_conflict_do_nothing())

    # -- llamada -------------------------------------------------------------------------------
    def completar(self, usuario_id: UUID, *, proposito: str, sistema: str, entrada: dict,
                  esquema: dict, max_tokens: int, version_prompt: str,
                  validar: Callable[[object], object], usar_cache: bool = True,
                  verificar: Callable[[], bool] | None = None,
                  limite: float | None = None) -> ResultadoIA:
        """`validar(json) -> datos` lanza ErrorValidacion si la salida no cumple las reglas.

        `verificar()` se llama ANTES de cada envío (también del reintento): si devuelve False no
        sale nada (`no_disponible`/`no_aprobado`). `limite` es el plazo (time.monotonic) de toda la
        operación de la que forma parte esta llamada."""
        if (motivo := self.motivo_deshabilitada()) is not None:
            return ResultadoIA("deshabilitada", codigo=motivo)
        sol = SolicitudIA(proposito, self.modelo, sistema, prompts.a_json(entrada), esquema, max_tokens)
        if sol.bytes_totales() > prompts.MAX_BYTES_PROMPT:
            return ResultadoIA("no_disponible", codigo="entrada_demasiado_grande")
        clave = self.clave_cache(proposito, version_prompt, esquema, entrada)
        if usar_cache:
            with self.fabrica.begin() as s:
                guardada = self.buscar_cache(s, usuario_id, clave)
            if guardada is not None:
                try:
                    return ResultadoIA("cache", validar(guardada))
                except ErrorValidacion:
                    pass  # respuesta guardada que ya no cumple: se vuelve a pedir
        resultado, crudo = self._llamar(usuario_id, sol, version_prompt, validar, verificar, limite)
        if usar_cache and resultado.estado == "usada":
            with self.fabrica.begin() as s:
                self.guardar_cache(s, usuario_id, clave, proposito, version_prompt, crudo)
        return resultado

    def _llamar(self, usuario_id: UUID, sol: SolicitudIA, version_prompt: str,
                validar: Callable[[object], object], verificar=None,
                limite_operacion: float | None = None) -> tuple[ResultadoIA, object | None]:
        p_in, p_out = PRECIOS[self.modelo]
        maximo = reserva_maxima(sol.bytes_totales(), sol.max_tokens, p_in, p_out)
        ultimo = ResultadoIA("no_disponible")
        limite = time.monotonic() + self.config.ia_timeout_total_segundos  # llamada + reintento
        if limite_operacion is not None:
            limite = min(limite, limite_operacion)
        for intento in (1, 2):  # un solo reintento propio, con nueva reserva
            restante = limite - time.monotonic()
            if restante < (MIN_REINTENTO_S if intento == 2 else 0.1):
                agotado = ResultadoIA("no_disponible", codigo="plazo_agotado")
                return (ultimo if intento == 2 else agotado), None
            if verificar is not None and not verificar():  # releer y comprobar antes de enviar
                return (ultimo if intento == 2 else ResultadoIA("no_disponible", codigo="no_aprobado")), None
            sol = replace(sol, timeout=max(0.1, min(self.config.ia_timeout_segundos, restante)))
            reserva = self.tope.reservar(usuario_id, sol.proposito, self.modelo, version_prompt,
                                         maximo, p_in, p_out)
            if reserva is None:
                return ResultadoIA("tope_agotado"), None
            # --- sin transacción abierta desde aquí hasta la conciliación ---
            try:
                resp = self.proveedor.completar(sol)
            except ErrorProveedor as e:
                self._conciliar(reserva, "fallido" if e.seguro else "incierto", error_codigo=e.codigo)
                ultimo = ResultadoIA("no_disponible", codigo=e.codigo)
                if e.reintentable and intento == 1:
                    self.dormir(min(self.config.ia_espera_reintento_segundos,
                                    max(0.0, limite - time.monotonic() - MIN_REINTENTO_S)))
                    continue
                return ultimo, None
            except Exception as e:  # resultado desconocido: se carga la reserva completa
                self._conciliar(reserva, "incierto", error_codigo="desconocido")
                registro.warning("fallo inesperado del proveedor (%s)", type(e).__name__)
                return ResultadoIA("no_disponible", codigo="desconocido"), None
            costo = costo_usd(resp.tokens_entrada, resp.tokens_salida, p_in, p_out)
            datos = crudo = None
            codigo = None
            if resp.stop_reason != "end_turn":
                codigo = "rechazo" if resp.stop_reason == "refusal" else "corte"
            else:
                try:
                    crudo = json.loads(resp.texto)
                    datos = validar(crudo)
                except (ValueError, ErrorValidacion):  # JSONDecodeError es ValueError
                    codigo = "respuesta_invalida"
            # Se cobra siempre que el proveedor informó uso, también una respuesta inválida.
            self._conciliar(reserva, "completado", costo=costo, tokens_entrada=resp.tokens_entrada,
                            tokens_salida=resp.tokens_salida, id_solicitud=resp.id_solicitud,
                            error_codigo=codigo)
            if codigo:
                return ResultadoIA("respuesta_invalida", codigo=codigo), None
            return ResultadoIA("usada", datos), crudo
        return ultimo, None

    def _conciliar(self, reserva, estado: str, **kw) -> None:
        try:
            self.tope.conciliar(reserva, estado, **kw)
        except Exception as e:  # la reserva se recuperará como incierta al vencer
            registro.error("no se pudo conciliar el consumo de IA (%s)", type(e).__name__)

    # -- consumo ------------------------------------------------------------------------------
    def consumo(self, s: Session, mes: date | None = None) -> dict:
        mes = mes or self.mes()
        e = self.tope.estado(s, mes)
        motivo = self.motivo_deshabilitada()
        if motivo:
            estado = "deshabilitada"
        elif e.bloqueada_por_sobrecosto:
            estado, motivo = "bloqueada", "sobrecosto"
        elif e.gastado + e.reservado >= e.tope:
            estado, motivo = "tope_agotado", "tope_agotado"
        else:
            estado = "activa"
        return {
            "mes": mes, "modelo": self.modelo, "ia_habilitada": self.habilitada,
            "estado": estado, "motivo": motivo, "tope_usd": e.tope, "gastado_usd": e.gastado,
            "reservado_usd": e.reservado, "disponible_usd": e.disponible,
            "porcentaje_usado": e.porcentaje, "aviso_80": e.porcentaje >= 80 and e.tope > 0,
        }
