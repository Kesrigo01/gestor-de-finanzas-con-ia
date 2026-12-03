"""Tope de IA con PostgreSQL real: concurrencia, incierto, recuperación y ausencia de bloqueos.

El proveedor es siempre `IAFalsa`: ninguna prueba llama al real.
"""

import json
import threading
import time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.config import Config
from app.db import crear_fabrica, crear_motor
from app.modulos.ia import prompts
from app.modulos.ia.proveedor import PRECIOS, ErrorProveedor, IAFalsa, SolicitudIA
from app.modulos.ia.servicio import ServicioIA
from app.modulos.ia.tope import reserva_maxima
from pruebas.api.helpers import A, confirmar, crear_perfil, previa
from pruebas.api.helpers_ia import aprobacion, aprobar_importacion, clasificador, crear_tx
from pruebas.conftest import hacer_cliente
from pruebas.datos.csvs import csv_signo

USUARIO = UUID("00000000-0000-4000-8000-000000000001")
P_IN, P_OUT = PRECIOS["claude-haiku-5-5"]


def _servicio(bd, proveedor, tope="10.00", **extra) -> ServicioIA:
    config = Config(database_url=bd["url_app"], ia_habilitada=True, ia_tope_usd_mensual=Decimal(tope),
                    **extra)
    return ServicioIA(crear_fabrica(crear_motor(config.database_url)), config, proveedor,
                      dormir=lambda s: None)


def _pedir(ia: ServicioIA, usuario=USUARIO):
    entrada = {"x": "y"}
    return ia.completar(
        usuario, proposito="prueba", sistema="s", entrada=entrada, esquema={"type": "object"},
        max_tokens=2000, version_prompt="p-1", validar=lambda d: d, usar_cache=False)


def _maximo() -> Decimal:
    sol = SolicitudIA("prueba", "claude-haiku-5-5", "s", prompts.a_json({"x": "y"}),
                      {"type": "object"}, 2000)
    return reserva_maxima(sol.bytes_totales(), 2000, P_IN, P_OUT)


def _estado(motor_prop):
    with motor_prop.connect() as c:
        f = c.execute(text("SELECT reservado_usd, gastado_usd FROM consumo_ia_mensual")).first()
    return (Decimal(0), Decimal(0)) if f is None else (f[0], f[1])


def test_reservas_concurrentes_nunca_superan_el_tope(limpia, motor_prop):
    maximo = _maximo()
    tope = maximo * 5 + maximo / 2          # caben exactamente 5 reservas a la vez
    falsa = IAFalsa(por_defecto=lambda s: "{}", espera=threading.Event())
    ia = _servicio(limpia, falsa, tope=format(tope, "f"))
    resultados, maximos = [], []
    cerrojo = threading.Lock()

    def hilo():
        r = _pedir(ia)
        with cerrojo:
            resultados.append(r.estado)

    hilos = [threading.Thread(target=hilo) for _ in range(40)]
    for h in hilos:
        h.start()
    limite = time.time() + 30
    while time.time() < limite and (len(falsa.solicitudes) < 5 or len(resultados) < 35):
        time.sleep(0.02)
        maximos.append(sum(_estado(motor_prop)))
    # con las 5 llamadas en vuelo: 35 rechazadas, nada por encima del tope
    assert len(falsa.solicitudes) == 5 and sorted(resultados).count("tope_agotado") == 35
    reservado, gastado = _estado(motor_prop)
    assert reservado == maximo * 5 and gastado == 0 and reservado <= tope
    falsa.espera.set()
    for h in hilos:
        h.join(30)
    assert sorted(resultados) == ["tope_agotado"] * 35 + ["usada"] * 5
    reservado, gastado = _estado(motor_prop)
    assert reservado == 0 and gastado == Decimal("0.00020000") * 5 and max(maximos) <= tope


def test_reservas_secuenciales_se_detienen_al_llegar_al_tope(limpia, motor_prop):
    maximo = _maximo()
    falsa = IAFalsa(por_defecto=lambda s: ErrorProveedor("tiempo_limite", seguro=False))
    ia = _servicio(limpia, falsa, tope=format(maximo * 3, "f"))
    # cada tiempo límite es incierto y carga la reserva completa: a la cuarta ya no cabe
    estados = [_pedir(ia).estado for _ in range(5)]
    assert estados == ["no_disponible"] * 3 + ["tope_agotado"] * 2
    assert _estado(motor_prop) == (0, maximo * 3) and len(falsa.solicitudes) == 3


def test_conciliacion_unica_ante_conciliaciones_simultaneas(limpia, motor_prop):
    ia = _servicio(limpia, IAFalsa())
    reserva = ia.tope.reservar(USUARIO, "prueba", "claude-haiku-5-5", "p-1", _maximo(), P_IN, P_OUT)
    assert reserva is not None
    resultados = []

    def concilia():
        resultados.append(ia.tope.conciliar(reserva, "completado", costo=Decimal("0.0002")))

    hilos = [threading.Thread(target=concilia) for _ in range(8)]
    [h.start() for h in hilos]
    [h.join(30) for h in hilos]
    assert sorted(resultados) == [False] * 7 + [True]
    assert _estado(motor_prop) == (0, Decimal("0.0002"))


def _insertar_vieja(motor_prop, minutos: int, monto="0.001"):
    with motor_prop.begin() as c:
        c.execute(text("INSERT INTO consumo_ia_mensual (mes, reservado_usd) VALUES "
                       "(date_trunc('month', now() AT TIME ZONE 'America/Bogota')::date, :m) "
                       "ON CONFLICT (mes) DO UPDATE SET reservado_usd = consumo_ia_mensual.reservado_usd + :m"),
                  {"m": monto})
        c.execute(text(
            "INSERT INTO consumo_ia (usuario_id, mes, proposito, modelo, version_prompt, estado, "
            "reserva_usd, precio_entrada, precio_salida, creado_en) "
            "SELECT :u, date_trunc('month', now() AT TIME ZONE 'America/Bogota')::date, 'prueba', "
            "'claude-haiku-5-5', 'p-1', 'reservado', :m, 0.1, 0.5, now() - make_interval(mins => :min)"),
            {"u": USUARIO, "m": monto, "min": minutos})


def test_reservas_viejas_pasan_a_incierto_y_cargan_la_reserva(limpia, motor_prop):
    ia = _servicio(limpia, IAFalsa())
    _insertar_vieja(motor_prop, 11)
    _insertar_vieja(motor_prop, 2)      # reciente: se respeta
    assert _estado(motor_prop) == (Decimal("0.002"), 0)
    assert ia.tope.recuperar_viejas() == 1
    assert _estado(motor_prop) == (Decimal("0.001"), Decimal("0.001"))
    assert ia.tope.recuperar_viejas() == 0          # idempotente
    with motor_prop.connect() as c:
        estados = [r[0] for r in c.execute(text("SELECT estado FROM consumo_ia ORDER BY creado_en"))]
    assert estados == ["incierto", "reservado"]


def test_reservar_recupera_antes_de_admitir_y_la_conciliacion_tardia_no_cambia_nada(limpia, motor_prop):
    ia = _servicio(limpia, IAFalsa(por_defecto=lambda s: "{}"))
    _insertar_vieja(motor_prop, 30)
    with motor_prop.connect() as c:
        consumo_id = c.execute(text("SELECT id FROM consumo_ia")).scalar_one()
        mes = c.execute(text("SELECT mes FROM consumo_ia_mensual")).scalar_one()
    assert _pedir(ia).estado == "usada"             # reservar() recuperó la vieja antes
    reservado, gastado = _estado(motor_prop)
    assert reservado == 0 and gastado == Decimal("0.001") + Decimal("0.0002")
    from app.modulos.ia.tope import Reserva

    tarde = Reserva(consumo_id, mes, Decimal("0.001"))
    assert ia.tope.conciliar(tarde, "completado", costo=Decimal("0.0005")) is False
    assert _estado(motor_prop) == (0, gastado)       # nada cambió: ya era incierto


def test_arranque_recupera_reservas_viejas(limpia, motor_prop):
    _insertar_vieja(motor_prop, 20)
    c = hacer_cliente(limpia)   # el ciclo de vida de la app recupera al arrancar
    try:
        assert _estado(motor_prop) == (0, Decimal("0.001"))
    finally:
        c.__exit__(None, None, None)


def _app_conectada(motor_prop):
    with motor_prop.connect() as c:
        return c.execute(text(
            "SELECT count(*) FILTER (WHERE state LIKE 'idle in transaction%'), count(*) "
            "FROM pg_stat_activity WHERE usename = 'gestor_app' AND pid <> pg_backend_pid()")).first()


def _sin_bloqueo_en_el_tope(motor_prop):
    with motor_prop.begin() as c:
        c.execute(text("SET LOCAL lock_timeout = '1s'"))
        c.execute(text("SELECT mes FROM consumo_ia_mensual FOR UPDATE NOWAIT")).all()


def test_la_llamada_http_ocurre_sin_transaccion_ni_bloqueos_en_ejecutar(limpia, motor_prop):
    espera = threading.Event()
    falsa = IAFalsa(espera=espera)
    falsa.por_defecto = clasificador({"TIENDA LENTA": ("Ropa", "alta")})
    c = hacer_cliente(limpia, proveedor_ia=falsa, ia_habilitada=True)
    try:
        cu = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        t = crear_tx(c, cu, "Tienda Lenta")["id"]
        salida = {}
        aprob = aprobacion(c, [t])
        hilo = threading.Thread(target=lambda: salida.setdefault("r", c.post(
            f"{A}/clasificacion/ejecutar", json={"ids": [t], "usar_ia": True, **aprob})))
        hilo.start()
        assert falsa.entro.wait(15), "el proveedor no recibió la llamada"
        enTx, _total = _app_conectada(motor_prop)
        assert enTx == 0, "hay una transacción abierta mientras se espera a la IA"
        _sin_bloqueo_en_el_tope(motor_prop)
        reservado, _ = _estado(motor_prop)
        assert reservado > 0                         # la reserva ya está confirmada y visible
        espera.set()
        hilo.join(30)
        assert salida["r"].status_code == 200 and salida["r"].json()["ia_estado"] == "usada"
        assert _estado(motor_prop) == (0, Decimal("0.00020000"))
    finally:
        espera.set()
        c.__exit__(None, None, None)


def test_la_llamada_http_ocurre_despues_del_commit_en_confirmar(limpia, motor_prop):
    espera = threading.Event()
    falsa = IAFalsa(espera=espera)
    falsa.por_defecto = clasificador({"COMPRA LENTA": ("Ropa", "alta")})
    c = hacer_cliente(limpia, proveedor_ia=falsa, ia_habilitada=True)
    try:
        cu = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        perfil = crear_perfil(c)
        imp = previa(c, cu, perfil, csv_signo([("01/03/2026", "COMPRA LENTA 123456", "-45.000,00", "")]))
        salida = {}
        cuerpo = aprobar_importacion(c, imp["id"])
        hilo = threading.Thread(target=lambda: salida.setdefault("r", confirmar(c, imp["id"], **cuerpo)))
        hilo.start()
        assert falsa.entro.wait(15)
        enTx, _total = _app_conectada(motor_prop)
        assert enTx == 0
        _sin_bloqueo_en_el_tope(motor_prop)
        with motor_prop.connect() as con:           # la importación ya está confirmada y visible
            assert con.execute(text("SELECT count(*) FROM transacciones")).scalar() == 1
            assert con.execute(text("SELECT estado FROM importaciones")).scalar() == "confirmada"
        espera.set()
        hilo.join(30)
        assert salida["r"].status_code == 200 and salida["r"].json()["nuevas"] == 1
        assert '"por_ia":1' in salida["r"].headers["X-Clasificacion"]
    finally:
        espera.set()
        c.__exit__(None, None, None)


def test_un_fallo_de_la_ia_al_confirmar_no_deshace_la_importacion(limpia, motor_prop):
    falsa = IAFalsa(por_defecto=lambda s: ErrorProveedor("servidor", seguro=True, reintentable=True))
    c = hacer_cliente(limpia, proveedor_ia=falsa, ia_habilitada=True, ia_espera_reintento_segundos=0)
    try:
        cu = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        perfil = crear_perfil(c)
        imp = previa(c, cu, perfil, csv_signo([("01/03/2026", "COMPRA FALLIDA", "-45.000,00", ""),
                                                ("02/03/2026", "OTRA COSA", "-1.000,00", "")]))
        r = confirmar(c, imp["id"], **aprobar_importacion(c, imp["id"]))
        assert r.status_code == 200 and r.json()["nuevas"] == 2
        assert '"ia_estado":"no_disponible"' in r.headers["X-Clasificacion"]
        assert len(falsa.solicitudes) == 2          # un lote, un reintento
        with motor_prop.connect() as con:
            assert con.execute(text("SELECT count(*) FROM transacciones")).scalar() == 2
    finally:
        c.__exit__(None, None, None)


def test_importacion_respeta_enviar_ia_por_fila(limpia):
    falsa = IAFalsa(por_defecto=clasificador({}))
    c = hacer_cliente(limpia, proveedor_ia=falsa, ia_habilitada=True)
    try:
        cu = c.post(f"{A}/cuentas", json={"nombre": "P", "tipo": "ahorros"}).json()
        perfil = crear_perfil(c)
        imp = previa(c, cu, perfil, csv_signo([
            ("01/03/2026", "COMPRA VISIBLE ana@correo.com 12345", "-45.000,00", ""),
            ("02/03/2026", "COMPRA EXCLUIDA", "-1.000,00", ""),
            ("03/03/2026", "TRANSFERENCIA A PEDRO", "-2.000,00", "")]))
        filas = c.get(f"{A}/importaciones/{imp['id']}/filas").json()["items"]
        # la previa de la importación muestra el texto saneado exacto que se enviaría
        assert [f["texto_ia"] for f in filas] == ["COMPRA VISIBLE", "COMPRA EXCLUIDA", None]
        assert c.patch(f"{A}/importaciones/{imp['id']}/filas/2", json={"enviar_ia": False}).status_code == 200
        assert confirmar(c, imp["id"], **aprobar_importacion(c, imp["id"])).status_code == 200
        enviados = [i["texto"] for s in falsa.solicitudes for i in json.loads(s.usuario)["items"]]
        assert enviados == ["COMPRA VISIBLE"]
    finally:
        c.__exit__(None, None, None)
