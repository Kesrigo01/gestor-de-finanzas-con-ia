"""Proveedores de IA tras la interfaz `ProveedorIA`. Solo este módulo importa el SDK `anthropic`.

El proveedor no decide nada de negocio: envía la solicitud y devuelve texto y uso, o lanza
`ErrorProveedor` indicando si el fallo es *seguro* (el proveedor no pudo cobrar) o incierto.
"""

import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

import anthropic
import httpx2 as httpx

# USD por millón de tokens, para prompts de hasta 100 000 tokens (arquitectura §9; el sistema no
# permite prompts mayores). Un modelo que no esté aquí deshabilita la IA.
PRECIOS: dict[str, tuple[Decimal, Decimal]] = {
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
}


SEGUROS_5XX = {503, 529}  # 500 y los demás 5xx pudieron cobrar: inciertos


@dataclass(frozen=True)
class SolicitudIA:
    proposito: str
    modelo: str
    sistema: str
    usuario: str  # JSON delimitado: datos no confiables
    esquema: dict
    max_tokens: int
    timeout: float = 30.0  # segundos que le quedan a esta llamada (tope total de la operación)

    def bytes_totales(self) -> int:
        return sum(len(x.encode("utf-8")) for x in (
            self.sistema, self.usuario, json.dumps(self.esquema, separators=(",", ":"))))


@dataclass
class RespuestaProveedor:
    texto: str
    tokens_entrada: int
    tokens_salida: int
    id_solicitud: str | None = None
    stop_reason: str = "end_turn"


class ErrorProveedor(Exception):
    """`seguro`: el proveedor devolvió un error sin cobrar (se libera la reserva). Si no, el
    resultado es desconocido (tiempo límite, corte de red): la reserva queda como incierta."""

    def __init__(self, codigo: str, *, seguro: bool, reintentable: bool = False):
        super().__init__(codigo)
        self.codigo, self.seguro, self.reintentable = codigo, seguro, reintentable


class ProveedorIA(Protocol):
    def completar(self, solicitud: SolicitudIA) -> RespuestaProveedor: ...


class _TransportePlazoTotal(httpx.BaseTransport):
    """httpx aplica sus plazos por FASE (conexión, lectura entre bytes): un servidor que gotea un
    byte cada pocos segundos nunca los agota. Este transporte impone un plazo TOTAL por llamada: el
    plazo de la solicitud (`timeout`) se cuenta desde que sale hasta el último byte del cuerpo."""

    def __init__(self, base: httpx.BaseTransport):
        self._base = base

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        plazos = [v for v in request.extensions.get("timeout", {}).values() if v is not None]
        limite = time.monotonic() + min(plazos) if plazos else None
        respuesta = self._base.handle_request(request)
        if limite is None:
            return respuesta

        class Cuerpo(httpx.SyncByteStream):
            def __iter__(self_):
                for trozo in respuesta.stream:
                    if time.monotonic() > limite:
                        raise httpx.ReadTimeout("plazo total agotado", request=request)
                    yield trozo
                if time.monotonic() > limite:
                    raise httpx.ReadTimeout("plazo total agotado", request=request)

            def close(self_):
                respuesta.stream.close()

        return httpx.Response(respuesta.status_code, headers=respuesta.headers, stream=Cuerpo(),
                              extensions=respuesta.extensions, request=request)

    def close(self) -> None:
        self._base.close()


class ClaudeHaiku:
    """SDK oficial: sin reintentos propios del SDK, tiempo límite fijo, salida estructurada, sin
    pensamiento, sin muestreo, herramientas, caché de prompt ni lotes."""

    def __init__(self, api_key: str, timeout: float = 30.0, http_client=None, transporte=None):
        if http_client is None:
            http_client = anthropic.DefaultHttpxClient(
                transport=_TransportePlazoTotal(transporte or httpx.HTTPTransport()))
        extra = {"http_client": http_client}
        self._timeout = timeout
        self._cliente = anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=timeout, **extra)

    def completar(self, s: SolicitudIA) -> RespuestaProveedor:
        try:
            r = self._cliente.with_options(timeout=min(self._timeout, s.timeout)).messages.create(
                model=s.modelo, max_tokens=s.max_tokens, system=s.sistema,
                messages=[{"role": "user", "content": s.usuario}],
                thinking={"type": "disabled"},
                output_config={"format": {"type": "json_schema", "schema": s.esquema}},
            )
        except anthropic.APITimeoutError as e:
            raise ErrorProveedor("tiempo_limite", seguro=False) from e
        except anthropic.APIConnectionError as e:
            raise ErrorProveedor("conexion", seguro=False) from e
        except anthropic.RateLimitError as e:
            raise ErrorProveedor("limite_tasa", seguro=True, reintentable=True) from e
        except anthropic.APIStatusError as e:
            if e.status_code in SEGUROS_5XX:  # error declarado del proveedor: no cobra
                raise ErrorProveedor("servidor", seguro=True, reintentable=True) from e
            if e.status_code >= 500 or e.status_code == 408:  # 502, 504…: pudo haber cobro
                raise ErrorProveedor(f"http_{e.status_code}", seguro=False, reintentable=True) from e
            raise ErrorProveedor(f"http_{e.status_code}", seguro=True) from e
        except Exception as e:
            raise ErrorProveedor("desconocido", seguro=False) from e
        texto = next((b.text for b in r.content if b.type == "text"), "")
        u = r.usage
        entrada = (u.input_tokens or 0) + (u.cache_creation_input_tokens or 0) \
            + (u.cache_read_input_tokens or 0)
        return RespuestaProveedor(
            texto=texto, tokens_entrada=entrada, tokens_salida=u.output_tokens or 0,
            id_solicitud=getattr(r, "_request_id", None) or r.id, stop_reason=r.stop_reason or "",
        )


@dataclass
class IAFalsa:
    """Proveedor de pruebas: nunca sale a la red. Guarda cada solicitud recibida.

    `respuestas`: cola; cada elemento es un `RespuestaProveedor`, un `str` (texto JSON), una
    excepción (se lanza) o un callable `(solicitud) -> cualquiera de los anteriores`. Vacía,
    usa `por_defecto` si existe.
    """

    respuestas: list = field(default_factory=list)
    por_defecto: Callable | None = None
    latencia: float = 0.0
    espera: threading.Event | None = None  # bloquea la llamada hasta que se active (concurrencia)
    entro: threading.Event = field(default_factory=threading.Event)
    tokens_entrada: int = 1000
    tokens_salida: int = 200
    solicitudes: list[SolicitudIA] = field(default_factory=list)
    _cerrojo: threading.Lock = field(default_factory=threading.Lock)

    def completar(self, s: SolicitudIA) -> RespuestaProveedor:
        with self._cerrojo:
            self.solicitudes.append(s)
            siguiente = self.respuestas.pop(0) if self.respuestas else self.por_defecto
        self.entro.set()
        if self.espera is not None:
            self.espera.wait(10)
        if self.latencia:
            time.sleep(self.latencia)
        if callable(siguiente):
            siguiente = siguiente(s)
        if isinstance(siguiente, BaseException):
            raise siguiente
        if isinstance(siguiente, RespuestaProveedor):
            return siguiente
        if siguiente is None:
            raise ErrorProveedor("sin_respuesta_programada", seguro=True)
        return RespuestaProveedor(str(siguiente), self.tokens_entrada, self.tokens_salida,
                                  id_solicitud="req_falsa")
