"""ClaudeHaiku contra un transporte HTTP simulado: no sale a la red ni usa una clave real."""

import json

import anthropic
import httpx2 as httpx
import pytest

from app.modulos.ia.proveedor import ClaudeHaiku, ErrorProveedor, SolicitudIA

SOL = SolicitudIA("clasificacion", "claude-haiku-5-5", "sistema", '{"x":1}',
                  {"type": "object", "properties": {}, "additionalProperties": False}, 2000)


def mensaje(texto='{"resultados":[]}', stop="end_turn", entrada=123, salida=45):
    return {"id": "msg_x", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
            "content": [{"type": "text", "text": texto}], "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": entrada, "output_tokens": salida}}


def proveedor(manejador):
    cliente = anthropic.DefaultHttpxClient(transport=httpx.MockTransport(manejador))
    return ClaudeHaiku("clave-de-prueba", timeout=30, http_client=cliente)


def test_peticion_cumple_el_contrato_del_diseno():
    vistas = []

    def manejador(req: httpx.Request):
        vistas.append(req)
        return httpx.Response(200, json=mensaje(), headers={"request-id": "req_1"})

    r = proveedor(manejador).completar(SOL)
    assert len(vistas) == 1
    cuerpo = json.loads(vistas[0].content)
    assert cuerpo["model"] == "claude-haiku-5-5" and cuerpo["max_tokens"] == 2000
    assert cuerpo["thinking"] == {"type": "disabled"}
    assert cuerpo["output_config"] == {"format": {"type": "json_schema", "schema": SOL.esquema}}
    assert cuerpo["system"] == "sistema" and cuerpo["messages"] == [{"role": "user", "content": '{"x":1}'}]
    for prohibido in ("temperature", "top_p", "top_k", "tools", "cache_control", "stream"):
        assert prohibido not in cuerpo
    assert (r.tokens_entrada, r.tokens_salida, r.stop_reason) == (123, 45, "end_turn")
    assert r.id_solicitud == "req_1"


def test_el_plazo_restante_limita_el_timeout_de_la_llamada():
    visto = []

    def manejador(req):
        visto.append(req.extensions["timeout"])
        return httpx.Response(200, json=mensaje())

    from dataclasses import replace

    proveedor(manejador).completar(replace(SOL, timeout=2.5))
    assert visto[0]["read"] == 2.5 and visto[0]["connect"] == 2.5


def test_cuenta_tokens_de_cache_como_entrada():
    m = mensaje()
    m["usage"].update(cache_creation_input_tokens=10, cache_read_input_tokens=5)
    r = proveedor(lambda req: httpx.Response(200, json=m)).completar(SOL)
    assert r.tokens_entrada == 138


@pytest.mark.parametrize("estado, codigo, seguro, reintentable", [
    (429, "limite_tasa", True, True), (503, "servidor", True, True),
    (529, "servidor", True, True),
    # ambiguos: pudo haber cobro, así que son inciertos (reserva completa), no «fallidos»
    (500, "http_500", False, True), (502, "http_502", False, True), (504, "http_504", False, True), (408, "http_408", False, True),
    (400, "http_400", True, False), (401, "http_401", True, False),
])
def test_errores_http_sin_reintento_del_sdk(estado, codigo, seguro, reintentable):
    llamadas = []

    def manejador(req):
        llamadas.append(1)
        return httpx.Response(estado, json={"type": "error", "error": {"type": "x", "message": "m"}})

    with pytest.raises(ErrorProveedor) as e:
        proveedor(manejador).completar(SOL)
    assert (e.value.codigo, e.value.seguro, e.value.reintentable) == (codigo, seguro, reintentable)
    assert len(llamadas) == 1  # max_retries=0: el SDK no reintenta


def test_tiempo_limite_y_corte_de_red_son_inciertos():
    def agotado(req):
        raise httpx.ReadTimeout("tiempo", request=req)

    def cortado(req):
        raise httpx.ConnectError("corte", request=req)

    with pytest.raises(ErrorProveedor) as e1:
        proveedor(agotado).completar(SOL)
    assert (e1.value.codigo, e1.value.seguro) == ("tiempo_limite", False)
    with pytest.raises(ErrorProveedor) as e2:
        proveedor(cortado).completar(SOL)
    assert (e2.value.codigo, e2.value.seguro, e2.value.reintentable) == ("conexion", False, False)


def test_devuelve_stop_reason_de_rechazo_y_corte():
    for stop in ("refusal", "max_tokens"):
        r = proveedor(lambda req, s=stop: httpx.Response(200, json=mensaje("", s))).completar(SOL)
        assert r.stop_reason == stop and r.texto == ""


def test_plazo_total_real_ante_un_servidor_que_gotea():
    """httpx solo limita cada fase; el transporte impone un plazo TOTAL por llamada."""
    import time
    from dataclasses import replace

    class Gotea(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(20):          # 20 trozos de 0,2 s: 4 s en total, cada uno dentro del plazo de lectura
                time.sleep(0.2)
                yield b" "

    gotero = ClaudeHaiku("clave-de-prueba", timeout=30,
                         transporte=httpx.MockTransport(
                             lambda req: httpx.Response(200, stream=Gotea(),
                                                        headers={"content-type": "application/json"})))
    inicio = time.monotonic()
    with pytest.raises(ErrorProveedor) as e:
        gotero.completar(replace(SOL, timeout=0.7))
    assert (e.value.codigo, e.value.seguro) == ("tiempo_limite", False)
    assert time.monotonic() - inicio < 1.5          # no esperó los 4 s

    ok = ClaudeHaiku("clave-de-prueba", timeout=30,
                     transporte=httpx.MockTransport(lambda req: httpx.Response(200, json=mensaje())))
    assert ok.completar(replace(SOL, timeout=5)).tokens_entrada == 123   # lo normal no cambia
